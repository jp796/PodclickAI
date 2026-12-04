"""
Instagram through JP's own Meta app — "Instagram API with Instagram Login".

Why this exists: GHL's Social Planner can't set Instagram's AI label, and Meta may
require that label on realistic AI video or audio (the HeyGen twin, the cloned
voice). Publishing through our own app lets every reel carry `is_ai_generated`.

The app stays in Development mode: JP has a role on it and the account is his own,
which is Standard Access — no App Review. Scopes: instagram_business_basic and
instagram_business_content_publish. The account must be Business or Creator.

Flow (developers.facebook.com/docs/instagram-platform/content-publishing):
    POST /{ig-user-id}/media           media_type=REELS, video_url, caption,
                                       share_to_feed, is_ai_generated  -> container id
    GET  /{container-id}?fields=status_code   IN_PROGRESS -> FINISHED | ERROR | EXPIRED
    POST /{ig-user-id}/media_publish   creation_id                    -> media id

The API can't schedule; services/ig_queue.py holds posts and publishes them on the
day. Containers expire after 24h, so they are created at publish time.

Token: a 60-day long-lived token, seeded from META_IG_ACCESS_TOKEN (or the connect
script) and kept in data/meta_instagram.json (0600). It is refreshed with
GET /refresh_access_token once it is a week old (Meta requires >= 24h).

The token never leaves this module in readable form: it goes in request params,
httpx's request logging is silenced, and every error string is scrubbed.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

import httpx

GRAPH = "https://graph.instagram.com/v27.0"
REFRESH_URL = "https://graph.instagram.com/refresh_access_token"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TOKEN_FILE = DATA_DIR / "meta_instagram.json"

POLL_INTERVAL_S = 20         # Meta suggests polling about once a minute; reels are usually ready sooner
POLL_TIMEOUT_S = 600         # give up after 10 minutes; the container is never published
REFRESH_AFTER = timedelta(days=7)
MIN_TOKEN_AGE = timedelta(hours=24)
CAPTION_MAX = 2200

# httpx logs every request URL at INFO, and the token rides in the query string.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)


class MetaError(Exception):
    """A Meta API call failed. The message is safe to store and show (token scrubbed)."""


class ContainerNotReady(MetaError):
    """The container ended in ERROR or EXPIRED, or never finished. Nothing was published."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def scrub(text: Any, token: str = "") -> str:
    s = str(text)
    for t in {token, _stored_token_quiet()}:
        if t and len(t) > 8:
            s = s.replace(t, "[token]")
    return s


# ── token store ──────────────────────────────────────────────────────────────

def _stored_token_quiet() -> str:
    try:
        return str(json.loads(TOKEN_FILE.read_text()).get("access_token") or "")
    except Exception:
        return ""


def _seed_token() -> str:
    try:
        from services.media.base import setting
        return str(setting("meta_ig_access_token", "") or "").strip()
    except Exception:
        return os.getenv("META_IG_ACCESS_TOKEN", "").strip()


def load_token() -> Optional[Dict[str, Any]]:
    """The stored token record, or one seeded from META_IG_ACCESS_TOKEN. None if neither."""
    try:
        rec = json.loads(TOKEN_FILE.read_text())
        if rec.get("access_token"):
            return rec
    except FileNotFoundError:
        pass
    except Exception:
        return None
    seed = _seed_token()
    if not seed:
        return None
    rec = {"access_token": seed, "saved_at": _now().isoformat(), "refreshed_at": None,
           "expires_at": None, "user_id": "", "username": "", "source": "env"}
    save_token(rec)
    return rec


def save_token(rec: Dict[str, Any]) -> None:
    """Atomic write, created 0600 from the start (no readable window)."""
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(TOKEN_FILE.parent), prefix=".meta_ig.", suffix=".tmp")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(rec, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, TOKEN_FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def configured() -> bool:
    """True when a token is on hand. Story Desk then sends Instagram here, not to GHL."""
    return load_token() is not None


def _parse(ts: Any) -> Optional[datetime]:
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def refresh_due(rec: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    now = now or _now()
    saved = _parse(rec.get("saved_at"))
    last = _parse(rec.get("refreshed_at")) or saved
    if saved and now - saved < MIN_TOKEN_AGE and not rec.get("refreshed_at"):
        return False
    return last is None or now - last >= REFRESH_AFTER


def expires_soon(rec: Dict[str, Any], days: int = 10, now: Optional[datetime] = None) -> bool:
    exp = _parse(rec.get("expires_at"))
    return bool(exp and exp - (now or _now()) <= timedelta(days=days))


# ── client ───────────────────────────────────────────────────────────────────

class InstagramClient:
    def __init__(self, token: str, user_id: str = "", *,
                 transport: Optional[httpx.AsyncBaseTransport] = None,
                 poll_interval: float = POLL_INTERVAL_S, poll_timeout: float = POLL_TIMEOUT_S,
                 sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep):
        self._token = token
        self.user_id = user_id
        self._transport = transport
        self._poll_interval = poll_interval
        self._poll_timeout = poll_timeout
        self._sleep = sleep

    @classmethod
    def from_store(cls, **kw: Any) -> "InstagramClient":
        rec = load_token()
        if not rec:
            raise MetaError("Instagram isn't connected — run scripts/meta_ig_connect.py.")
        return cls(rec["access_token"], str(rec.get("user_id") or ""), **kw)

    async def _call(self, method: str, url: str, params: Optional[Dict[str, Any]] = None,
                    data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        q = dict(params or {})
        body = dict(data) if data is not None else None
        if body is not None:
            body["access_token"] = self._token
        else:
            q["access_token"] = self._token
        try:
            async with httpx.AsyncClient(timeout=60, transport=self._transport) as c:
                r = await c.request(method, url, params=q, data=body)
        except httpx.HTTPError as exc:
            # Never str(exc) raw: httpx puts the full URL (with the token) in it.
            raise MetaError(scrub(f"network error talking to Instagram ({type(exc).__name__})", self._token))
        try:
            payload = r.json()
        except ValueError:
            payload = {}
        if r.status_code >= 400 or (isinstance(payload, dict) and payload.get("error")):
            err = (payload or {}).get("error") or {}
            msg = err.get("error_user_msg") or err.get("message") or f"HTTP {r.status_code}"
            code = err.get("code")
            raise MetaError(scrub(f"Instagram said: {msg}" + (f" (code {code})" if code else ""), self._token))
        return payload if isinstance(payload, dict) else {}

    async def me(self) -> Dict[str, str]:
        d = await self._call("GET", f"{GRAPH}/me", params={"fields": "user_id,username,account_type"})
        return {"user_id": str(d.get("user_id") or d.get("id") or ""),
                "username": str(d.get("username") or ""),
                "account_type": str(d.get("account_type") or "")}

    async def _uid(self) -> str:
        if not self.user_id:
            self.user_id = (await self.me())["user_id"]
        if not self.user_id:
            raise MetaError("Instagram didn't return an account id for this token.")
        return self.user_id

    async def create_reel(self, video_url: str, caption: str, ai_generated: bool,
                          share_to_feed: bool = True) -> str:
        data: Dict[str, Any] = {"media_type": "REELS", "video_url": video_url,
                                "caption": (caption or "")[:CAPTION_MAX],
                                "share_to_feed": "true" if share_to_feed else "false"}
        if ai_generated:
            data["is_ai_generated"] = "true"
        d = await self._call("POST", f"{GRAPH}/{await self._uid()}/media", data=data)
        cid = str(d.get("id") or "")
        if not cid:
            raise MetaError("Instagram didn't return a container id.")
        return cid

    async def container_status(self, container_id: str) -> Dict[str, str]:
        d = await self._call("GET", f"{GRAPH}/{container_id}", params={"fields": "status_code,status"})
        return {"status_code": str(d.get("status_code") or ""), "status": str(d.get("status") or "")}

    async def wait_ready(self, container_id: str) -> None:
        deadline = time.monotonic() + self._poll_timeout
        while True:
            st = await self.container_status(container_id)
            code = st["status_code"]
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                detail = f" — {st['status']}" if st["status"] else ""
                raise ContainerNotReady(scrub(f"Instagram couldn't process the video ({code}{detail}).",
                                              self._token))
            if code == "PUBLISHED":
                raise ContainerNotReady("This container was already published.")
            if time.monotonic() >= deadline:
                raise ContainerNotReady("Instagram was still processing the video after "
                                        f"{int(self._poll_timeout // 60)} minutes; nothing was published.")
            await self._sleep(self._poll_interval)

    async def publish(self, container_id: str) -> str:
        d = await self._call("POST", f"{GRAPH}/{await self._uid()}/media_publish",
                             data={"creation_id": container_id})
        mid = str(d.get("id") or "")
        if not mid:
            raise MetaError("Instagram didn't return a media id after publishing.")
        return mid

    async def refresh(self) -> Dict[str, Any]:
        d = await self._call("GET", REFRESH_URL, params={"grant_type": "ig_refresh_token"})
        tok = str(d.get("access_token") or "")
        if not tok:
            raise MetaError("Instagram's token refresh returned no token.")
        self._token = tok
        return {"access_token": tok, "expires_in": int(d.get("expires_in") or 0)}


async def refresh_if_due(client: Optional[InstagramClient] = None,
                         now: Optional[datetime] = None) -> Optional[str]:
    """Refresh the stored token when it's a week old. Returns a warning to surface, or None."""
    rec = load_token()
    if not rec:
        return None
    now = now or _now()
    if refresh_due(rec, now):
        client = client or InstagramClient(rec["access_token"], str(rec.get("user_id") or ""))
        try:
            got = await client.refresh()
        except MetaError as exc:
            if expires_soon(rec, now=now):
                return f"Instagram token refresh failed and it expires soon: {exc}"
            return f"Instagram token refresh failed (will try again next run): {exc}"
        rec.update(access_token=got["access_token"], refreshed_at=now.isoformat(),
                   expires_at=((now + timedelta(seconds=got["expires_in"])).isoformat()
                               if got["expires_in"] else rec.get("expires_at")))
        save_token(rec)
        return None
    if expires_soon(rec, now=now):
        return "Instagram token expires within 10 days — run scripts/meta_ig_connect.py with a new one."
    return None
