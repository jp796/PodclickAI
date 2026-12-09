"""
Daily-show pickup: ship each weekday's finished Success Agent Daily episode to Buzzsprout.

The episode builder (episode-builder/, run by GitHub Actions around 3:17 a.m. Mountain)
uploads the day's draft to the private bucket:

    <bucket>/drafts/<date>/episode.mp3
    <bucket>/drafts/<date>/buzzsprout.json   {show, date, episode, title, description, audio}

Each scheduler pass (pipeline/scheduler.py, the one release worker; no second loop) calls
tick(). On a weekday with a planned episode, between 04:00 and 11:00 show time, every
5 minutes until the draft appears, it:

  1. downloads episode.mp3 to data/daily_show/<date>/,
  2. uploads it to Buzzsprout as a PRIVATE episode (blank episode number, so the daily
     show never takes numbers from the interview run),
  3. lines up the release in the existing queue at the schedule's publish time
     (06:00 America/Denver), or two minutes from now if that time has passed.

The scheduler then flips it public exactly like every other release, and JP can cancel or
move it from the queue before then.

Off unless DAILY_SHOW_PICKUP=true. Bucket: PODCLICK_PUBLIC_BASE_URL, or
PODCLICK_GCS_BUCKET (→ https://storage.googleapis.com/<bucket>).
Private access uses PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT (keyless local gcloud),
or optionally PODCLICK_GCS_CREDENTIALS_FILE, a read-only service-account JSON file.

State lives in data/daily_show_pickups.json, one record per date. A record stuck in
"uploading" (the app stopped mid-upload) is never retried automatically, because
Buzzsprout may already hold the episode; check Buzzsprout, then pick it up again with
force from the Content Board.
"""
import asyncio
import html
import json
import logging
import os
import re
import shutil
import subprocess
import time as clock
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from functools import lru_cache
from typing import Awaitable, Callable, Dict, Optional
from urllib.parse import urlsplit

from services import show_schedule

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover — Python 3.9+ ships zoneinfo
    from backports.zoneinfo import ZoneInfo  # type: ignore

_BASE = Path(__file__).resolve().parent.parent
DATA_DIR = _BASE / "data"
STATE_FILE = DATA_DIR / "daily_show_pickups.json"
WORK_DIR = DATA_DIR / "daily_show"

WINDOW_START = time(4, 0)
WINDOW_END = time(11, 0)
CHECK_EVERY = timedelta(minutes=5)
MAX_ATTEMPTS = 3
FRESH_FOR = timedelta(hours=8)  # automatic pickup only takes a build made this close to release (the 3:17 a.m. run)
JOB_PREFIX = "success_agent_daily:"

_logger = logging.getLogger("podclick.daily_show")
_last_check = None  # type: Optional[datetime]
_busy = set()

Fetcher = Callable[[str, Optional[Path]], Awaitable[Optional[bytes]]]


class PickupError(RuntimeError):
    pass


# ── Settings ─────────────────────────────────────────────────────────────────

def enabled() -> bool:
    return os.getenv("DAILY_SHOW_PICKUP", "").strip().lower() in ("1", "true", "yes")


def bucket_base() -> str:
    base = os.getenv("PODCLICK_PUBLIC_BASE_URL", "").strip()
    if base:
        return base.rstrip("/")
    bucket = os.getenv("PODCLICK_GCS_BUCKET", "").strip()
    return "https://storage.googleapis.com/%s" % bucket if bucket else ""


# ── State ────────────────────────────────────────────────────────────────────

def load_state() -> Dict[str, Dict]:
    if not STATE_FILE.exists():
        return {}
    try:
        data = json.loads(STATE_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except ValueError:
        _logger.warning("daily_show_pickups.json is unreadable; starting fresh")
        return {}


def _save_state(state: Dict[str, Dict]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True))
    tmp.replace(STATE_FILE)


def _record(day: str, **fields) -> Dict:
    state = load_state()
    rec = dict(state.get(day) or {}, date=day, updated_at=datetime.now(timezone.utc).isoformat())
    rec.update(fields)
    state[day] = rec
    _save_state(state)
    return rec


# ── Helpers ──────────────────────────────────────────────────────────────────

_URL = re.compile(r"(https?://[^\s<]+)")


def description_html(text: str) -> str:
    """Plain-text show notes (paragraphs, '- ' lists, bare URLs) → simple HTML for Buzzsprout."""
    blocks = [b for b in re.split(r"\n\s*\n", (text or "").strip()) if b.strip()]
    out = []
    for block in blocks:
        lines = [ln.rstrip() for ln in block.split("\n") if ln.strip()]
        heading = None
        if len(lines) > 1 and not lines[0].startswith("- ") and all(ln.startswith("- ") for ln in lines[1:]):
            heading, lines = lines[0], lines[1:]
        if all(ln.startswith("- ") for ln in lines):
            if heading:
                out.append("<p><strong>%s</strong></p>" % _inline(heading))
            out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % _inline(ln[2:]) for ln in lines))
        else:
            out.append("<p>%s</p>" % "<br>".join(_inline(ln) for ln in ([heading] if heading else []) + lines))
    return "".join(out)


def _inline(text: str) -> str:
    escaped = html.escape(text, quote=True)
    return _URL.sub(lambda m: '<a href="%s">%s</a>' % (m.group(1), m.group(1)), escaped)


def _parse_iso(value) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def release_at(schedule: Dict, day: str, now: datetime) -> datetime:
    """The schedule's publish moment for that day, or two minutes from now if it has passed."""
    planned = show_schedule.scheduled_at_utc(schedule, day)
    return planned if planned > now else now + timedelta(minutes=2)


@lru_cache(maxsize=1)
def _reader_credentials(filename: str, modified_ns: int):
    """Cache the read-only token; reloading a rotated file invalidates the cache."""
    from google.oauth2 import service_account

    return service_account.Credentials.from_service_account_file(
        filename, scopes=["https://www.googleapis.com/auth/devstorage.read_only"]
    )


@lru_cache(maxsize=1)
def _impersonated_token(account: str, executable: str, refresh_window: int) -> str:
    """Mint short-lived read-only account credentials; never expose CLI diagnostics."""
    result = subprocess.run(
        [executable, "auth", "print-access-token", "--impersonate-service-account=" + account, "--quiet"],
        capture_output=True, text=True, timeout=30,
    )
    token = result.stdout.strip()
    if result.returncode or not token or any(c.isspace() for c in token):
        raise PickupError("Private bucket impersonation failed; renew gcloud login and verify reader access")
    return token


def _gcs_headers(url: str) -> Dict[str, str]:
    """Authenticate only the configured bucket, never a custom CDN or redirect."""
    headers = {"Cache-Control": "no-cache"}
    filename = os.getenv("PODCLICK_GCS_CREDENTIALS_FILE", "").strip()
    impersonate = os.getenv("PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT", "").strip()
    bucket = os.getenv("PODCLICK_GCS_BUCKET", "").strip()
    target = urlsplit(url)
    if not (filename or impersonate) or not bucket or not (
        target.scheme == "https" and target.hostname == "storage.googleapis.com"
        and target.port in (None, 443) and target.username is None
        and target.path.startswith("/%s/" % bucket)
    ):
        return headers
    try:
        if impersonate:
            executable = os.getenv("PODCLICK_GCLOUD_PATH", "").strip() or shutil.which("gcloud") or str(Path.home() / "google-cloud-sdk/bin/gcloud")
            # Google access tokens last an hour. A 45-minute window bounds cache age.
            token = _impersonated_token(impersonate, executable, int(clock.time() // (45 * 60)))
            headers["authorization"] = "Bearer " + token
            return headers
        from google.auth.transport.requests import Request

        credential_file = Path(filename).expanduser()
        if not credential_file.is_absolute():
            credential_file = _BASE / credential_file
        credentials = _reader_credentials(str(credential_file), credential_file.stat().st_mtime_ns)
        credentials.before_request(Request(), "GET", url, headers)
    except PickupError:
        raise
    except Exception as exc:
        # Provider exceptions may contain sensitive request details; expose only the class.
        raise PickupError("Private bucket authentication failed (%s)" % type(exc).__name__) from None
    return headers


async def _http_fetch(url: str, dest: Optional[Path]) -> Optional[bytes]:
    """GET a bucket object. None on 404 (not uploaded yet); dest streams to disk."""
    import httpx

    headers = await asyncio.to_thread(_gcs_headers, url)
    private = any(key.lower() == "authorization" for key in headers)
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=300.0), follow_redirects=not private) as client:
        async with client.stream("GET", url, headers=headers) as resp:
            if resp.status_code == 404 or (resp.status_code == 403 and not private):
                return None
            if resp.status_code != 200:
                raise PickupError("Bucket returned %s" % resp.status_code)
            if dest is None:
                return await resp.aread()
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            with tmp.open("wb") as fh:
                async for chunk in resp.aiter_bytes():
                    fh.write(chunk)
            tmp.replace(dest)
            return b""


async def _buzzsprout_upload(mp3_path: str, title: str, description: str) -> Dict:
    from pipeline.upload import upload_episode

    return await upload_episode(mp3_path=mp3_path, title=title, description=description, episode_number=None, private=True)


def _queue_release(day: str, title: str, buzzsprout_id: str, when: datetime) -> Dict:
    from pipeline.scheduler import add_to_queue

    return add_to_queue(
        job_id=JOB_PREFIX + day,
        title=title,
        episode_number=0,
        buzzsprout_episode_id=buzzsprout_id,
        scheduled_at=when.timestamp(),
        youtube_url=None,
        source="automation",
    )


# ── Pickup ───────────────────────────────────────────────────────────────────

async def pickup(
    day: str,
    force: bool = False,
    now: Optional[datetime] = None,
    fetch: Optional[Fetcher] = None,
    upload: Optional[Callable[[str, str, str], Awaitable[Dict]]] = None,
    queue_release: Optional[Callable[[str, str, str, datetime], Dict]] = None,
) -> Dict:
    """Pick up one day's episode. Returns {status, ...}; status is one of
    queued | already | not_ready | no_episode | no_bucket | busy | stuck | failed."""
    now = now or datetime.now(timezone.utc)
    fetch = fetch or _http_fetch
    upload = upload or _buzzsprout_upload
    queue_release = queue_release or _queue_release

    try:
        schedule = show_schedule.load_schedule()
    except show_schedule.ScheduleError as exc:
        return {"status": "no_episode", "date": day, "message": str(exc)}
    ep = show_schedule.episode_for_date(schedule, day)
    if not ep:
        return {"status": "no_episode", "date": day, "message": "No Success Agent Daily episode is planned for %s." % day}
    base = bucket_base()
    if not base:
        return {"status": "no_bucket", "date": day, "message": "Set PODCLICK_GCS_BUCKET in .env so Podclick knows where the episodes land."}

    rec = load_state().get(day) or {}
    if rec.get("status") == "queued" and not force:
        return dict(rec, status="already")
    if rec.get("status") == "uploading" and not force:
        return dict(rec, status="stuck", message="A Buzzsprout upload for %s was interrupted. Check Buzzsprout for a private copy, then pick it up again with force." % day)
    if day in _busy:
        return {"status": "busy", "date": day}

    _busy.add(day)
    try:
        meta_raw = await fetch("%s/drafts/%s/buzzsprout.json" % (base, day), None)
        if meta_raw is None:
            return {"status": "not_ready", "date": day, "message": "The %s episode isn't in the bucket yet." % day}
        try:
            meta = json.loads(meta_raw.decode("utf-8"))
        except ValueError:
            raise PickupError("buzzsprout.json for %s is not valid JSON" % day)
        built = _parse_iso(meta.get("built_at"))
        planned = show_schedule.scheduled_at_utc(schedule, day)
        if built and built < planned - FRESH_FOR and not force:
            # A test run made days ago; this morning's build hasn't replaced it yet.
            return {"status": "not_ready", "date": day, "message": "The %s episode in the bucket is an older build (%s). Waiting for this morning's; ship it by hand to use the older one." % (day, built.isoformat())}
        title = (meta.get("title") or "").strip() or show_schedule.episode_heading(schedule, ep)
        description = description_html(meta.get("description") or "")
        audio_name = os.path.basename(meta.get("audio") or "episode.mp3")

        mp3 = WORK_DIR / day / audio_name
        got = await fetch("%s/drafts/%s/%s" % (base, day, audio_name), mp3)
        if got is None or not mp3.exists() or mp3.stat().st_size == 0:
            return {"status": "not_ready", "date": day, "message": "buzzsprout.json is up but %s isn't yet." % audio_name}

        attempts = int(rec.get("attempts") or 0) + 1
        _record(day, status="uploading", title=title, attempts=attempts, error=None)
        result = await upload(str(mp3), title, description)
        if not result.get("success") or not result.get("episode_id"):
            rec = _record(day, status="failed", error=result.get("error") or "Buzzsprout upload failed")
            return dict(rec, status="failed")

        buzz_id = str(result["episode_id"])
        when = release_at(schedule, day, now)
        _record(day, status="uploaded", buzzsprout_episode_id=buzz_id, buzzsprout_url=result.get("url"))
        entry = queue_release(day, title, buzz_id, when)
        rec = _record(day, status="queued", queue_entry_id=entry.get("entry_id"), release_at=when.isoformat(), picked_up_at=now.isoformat())
        _logger.info("daily show %s → Buzzsprout %s, release %s", day, buzz_id, when.isoformat())
        return dict(rec)
    except PickupError as exc:
        rec = _record(day, status="failed", error=str(exc))
        return dict(rec, status="failed")
    finally:
        _busy.discard(day)


async def tick(now: Optional[datetime] = None) -> Optional[Dict]:
    """One scheduler-pass check. Cheap when there's nothing to do."""
    global _last_check
    if not enabled():
        return None
    now = now or datetime.now(timezone.utc)
    if _last_check is not None and now - _last_check < CHECK_EVERY:
        return None
    try:
        schedule = show_schedule.load_schedule()
    except show_schedule.ScheduleError:
        return None
    local = now.astimezone(ZoneInfo(schedule.get("timezone") or "UTC"))
    if not (WINDOW_START <= local.time() < WINDOW_END):
        return None
    day = local.date().isoformat()
    if not show_schedule.episode_for_date(schedule, day):
        return None
    rec = load_state().get(day) or {}
    if rec.get("status") in ("queued", "uploading", "uploaded"):
        return None
    if rec.get("status") == "failed" and int(rec.get("attempts") or 0) >= MAX_ATTEMPTS:
        return None
    _last_check = now
    result = await pickup(day, now=now)
    if result.get("status") in ("queued", "failed"):
        await _notify(result)
    return result


async def _notify(result: Dict) -> None:
    try:
        from pipeline.telegram import send as tg_send

        if result.get("status") == "queued":
            msg = "🎙️ Success Agent Daily %s is on Buzzsprout (private), releasing %s.\n%s" % (result.get("date"), result.get("release_at"), result.get("title"))
        else:
            msg = "⚠️ Success Agent Daily %s didn't reach Buzzsprout: %s" % (result.get("date"), result.get("error"))
        await tg_send(msg)
    except Exception:
        _logger.warning("Could not send daily-show notification")


def status(day: str) -> Dict:
    rec = load_state().get(day) or {}
    return {"date": day, "enabled": enabled(), "bucket": bucket_base() or None, "record": rec or None}
