"""
Instagram post queue + daily publisher for the Meta connector.

The Instagram API can't schedule, so approved posts wait here and the 10:01
America/Chicago job (main.py) publishes the ones that are due.

Item life cycle:
    queued ──claim──> publishing ──> published
                          │──> failed        (nothing reached Instagram; safe to re-queue)
                          └──> needs_review  (the outcome is unknown: check Instagram first)
    queued ──> stale     (more than MAX_LATE overdue: a day-late local story is worse than none)

Rules that keep a post from going out twice:
  * every read-modify-write holds an fcntl lock on data/ig_queue.lock, so the cron,
    the startup catch-up and a Story Desk approve can't trample each other, even
    across processes;
  * an item is marked `publishing` on disk before any call to Meta;
  * an error during media_publish (or a crash, found at startup as a leftover
    `publishing`) becomes `needs_review`, never a retry;
  * enqueue is idempotent on its key (job:story:instagram).
"""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
import uuid
from contextlib import contextmanager
from datetime import date, datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Iterator, List, Optional, Set

from services import meta_instagram as meta

DATA_DIR = meta.DATA_DIR
QUEUE_FILE = DATA_DIR / "ig_queue.json"
LOCK_FILE = DATA_DIR / "ig_queue.lock"
POST_LOCAL_TIME = dtime(10, 0)          # 10am Central, same as the rest of Story Desk
POST_TZ = "America/Chicago"
MAX_LATE = timedelta(hours=24)
BOOKED = ("queued", "publishing", "published", "needs_review")

Notify = Callable[[str], Awaitable[Any]]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def publish_time(day: date) -> datetime:
    """10:00 America/Chicago on `day`, in UTC (DST-correct)."""
    from zoneinfo import ZoneInfo
    return datetime.combine(day, POST_LOCAL_TIME, tzinfo=ZoneInfo(POST_TZ)).astimezone(timezone.utc)


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse(ts: str) -> datetime:
    d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ── storage ──────────────────────────────────────────────────────────────────

@contextmanager
def _locked() -> Iterator[None]:
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, "a+") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def _read() -> List[Dict[str, Any]]:
    try:
        data = json.loads(QUEUE_FILE.read_text())
    except FileNotFoundError:
        return []
    return data if isinstance(data, list) else []


def _write(items: List[Dict[str, Any]]) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(QUEUE_FILE.parent), prefix=".ig_queue.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(items, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, QUEUE_FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def _update(item_id: str, **fields: Any) -> Dict[str, Any]:
    with _locked():
        items = _read()
        for it in items:
            if it["id"] == item_id:
                it.update(fields, updated_at=_iso(_now()))
                _write(items)
                return dict(it)
    raise KeyError(item_id)


def items() -> List[Dict[str, Any]]:
    with _locked():
        return _read()


def enqueue(*, key: str, caption: str, video_url: str, ai_generated: bool, publish_at: datetime,
            job_id: str = "", story: Any = None) -> Dict[str, Any]:
    """Add a post, or return the existing one with the same key (re-approve can't double-queue)."""
    with _locked():
        queue = _read()
        for it in queue:
            if it.get("key") == key:
                return dict(it)
        it = {"id": uuid.uuid4().hex[:12], "key": key, "job_id": job_id, "story": story,
              "caption": (caption or "")[:meta.CAPTION_MAX], "video_url": video_url,
              "ai_generated": bool(ai_generated), "publish_at": _iso(publish_at),
              "status": "queued", "created_at": _iso(_now()), "updated_at": _iso(_now()),
              "creation_id": "", "media_id": "", "error": ""}
        queue.append(it)
        _write(queue)
        return dict(it)


def booked_dates() -> Set[date]:
    """Central-time days that already have an Instagram post queued or out."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(POST_TZ)
    return {_parse(it["publish_at"]).astimezone(tz).date()
            for it in items() if it.get("status") in BOOKED}


# ── publishing ───────────────────────────────────────────────────────────────

def _claim_due(now: datetime) -> Dict[str, List[Dict[str, Any]]]:
    claimed, stale = [], []
    with _locked():
        queue = _read()
        for it in queue:
            if it.get("status") != "queued" or _parse(it["publish_at"]) > now:
                continue
            if now - _parse(it["publish_at"]) > MAX_LATE:
                it.update(status="stale", updated_at=_iso(now),
                          error=f"Missed its {it['publish_at']} slot by more than a day; not posted.")
                stale.append(dict(it))
            else:
                it.update(status="publishing", claimed_at=_iso(now), updated_at=_iso(now))
                claimed.append(dict(it))
        if claimed or stale:
            _write(queue)
    return {"claimed": claimed, "stale": stale}


def recover_interrupted(now: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Startup only: a leftover `publishing` means a crash mid-publish. Don't guess — flag it."""
    now = now or _now()
    flagged = []
    with _locked():
        queue = _read()
        for it in queue:
            if it.get("status") == "publishing":
                it.update(status="needs_review", updated_at=_iso(now),
                          error="PodClick stopped while publishing this; check Instagram before re-posting.")
                flagged.append(dict(it))
        if flagged:
            _write(queue)
    return flagged


def _label(it: Dict[str, Any]) -> str:
    first = (it.get("caption") or "").strip().splitlines()[0:1]
    return (first[0][:60] if first else it["id"])


async def publish_due(client: Optional[meta.InstagramClient] = None, *, now: Optional[datetime] = None,
                      notify: Optional[Notify] = None) -> Dict[str, Any]:
    now = now or _now()
    got = _claim_due(now)
    out: Dict[str, Any] = {"published": [], "failed": [], "needs_review": [], "stale": got["stale"]}
    if notify:
        for it in got["stale"]:
            await notify(f"⚠️ Instagram post skipped — more than a day late: {_label(it)}")
    if not got["claimed"]:
        return out
    if client is None:
        try:
            client = meta.InstagramClient.from_store()
        except meta.MetaError as exc:
            for it in got["claimed"]:
                out["failed"].append(_update(it["id"], status="failed", error=str(exc)))
            if notify:
                await notify(f"⚠️ {len(got['claimed'])} Instagram post(s) not published: {exc}")
            return out
    for it in got["claimed"]:
        stage = "container"
        try:
            cid = await client.create_reel(it["video_url"], it["caption"], it["ai_generated"])
            _update(it["id"], creation_id=cid)
            await client.wait_ready(cid)
            stage = "publish"
            mid = await client.publish(cid)
            out["published"].append(_update(it["id"], status="published", media_id=mid,
                                             published_at=_iso(_now()), error=""))
        except Exception as exc:   # noqa: BLE001 — every failure must land in the queue, not vanish
            msg = meta.scrub(exc if isinstance(exc, meta.MetaError) else f"{type(exc).__name__}: {exc}")
            if stage == "publish":
                # media_publish may have gone through even though we saw an error.
                out["needs_review"].append(_update(it["id"], status="needs_review", error=msg))
                if notify:
                    await notify(f"⚠️ Instagram publish unclear — check the account before re-posting: "
                                 f"{_label(it)} ({msg})")
            else:
                out["failed"].append(_update(it["id"], status="failed", error=msg))
                if notify:
                    await notify(f"⚠️ Instagram post failed (nothing went out): {_label(it)} ({msg})")
    return out


async def _telegram(text: str) -> bool:
    try:
        from pipeline import telegram
        if not telegram.is_configured():
            return False
        return await telegram.send(text)
    except Exception:
        return False


async def run(*, startup: bool = False, notify: Optional[Notify] = None) -> Dict[str, Any]:
    """The cron / startup entry point. Does nothing when the Meta connector isn't set up."""
    notify = notify or _telegram
    if not meta.configured():
        return {"skipped": "Meta connector not configured"}
    flagged = recover_interrupted() if startup else []
    for it in flagged:
        await notify(f"⚠️ Instagram post may or may not have gone out (PodClick restarted mid-publish): "
                     f"{_label(it)}")
    warn = await meta.refresh_if_due()
    if warn:
        await notify(f"⚠️ {warn}")
    result = await publish_due(notify=notify)
    result["recovered"] = flagged
    return result
