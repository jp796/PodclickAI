"""Self-hosted feed + analytics — /analytics page, /api/analytics/*, /api/hosting/*,
and the /hosting/public/* file route.

Mounted WITHOUT a prefix (`app.include_router(hosting_router)`), so every path is
absolute. Handlers are thin: the real work lives in services.hosting.{store, feed,
storage, analytics}, which are imported lazily inside each handler so this router
loads (and its tests run) whether or not those modules are present.

Nothing here writes to Buzzsprout. POST /api/analytics/snapshot performs a
Buzzsprout GET only (via analytics.run_daily_snapshot). No secret ever appears in
a response — "configured" is a boolean.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse

router = APIRouter()

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"
DATA_DIR = ROOT / "data"
PUBLIC_DIR = DATA_DIR / "hosting" / "public"

_CONTENT_TYPES = {
    ".xml": "application/rss+xml; charset=utf-8",
    ".rss": "application/rss+xml; charset=utf-8",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".json": "application/json",
}


def _bad(msg: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"detail": msg}, status_code=status)


async def _json_body(request: Request) -> Optional[Dict[str, Any]]:
    try:
        body = await request.json()
    except Exception:
        return None
    return body if isinstance(body, dict) else None


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _buzzsprout_configured() -> bool:
    from config import settings

    return bool(settings.buzzsprout_api_key and settings.buzzsprout_podcast_id)


def _cpm() -> Dict[str, float]:
    from config import settings

    return {
        "preroll": float(settings.sponsor_cpm_preroll),
        "midroll": float(settings.sponsor_cpm_midroll),
        "postroll": float(settings.sponsor_cpm_postroll),
    }


# ── page ──────────────────────────────────────────────────────────────────────

@router.get("/analytics")
async def analytics_page():
    page = FRONTEND / "analytics.html"
    if not page.is_file():
        return Response("The Analytics page isn't on site yet.", status_code=404,
                        media_type="text/plain")
    return FileResponse(page)


# ── analytics ─────────────────────────────────────────────────────────────────

@router.get("/api/analytics/summary")
async def analytics_summary():
    from services.hosting import analytics, storage, store

    snapshots = analytics.load_snapshots(source="buzzsprout")
    metrics = analytics.compute_metrics(snapshots, cpm=_cpm())
    out: Dict[str, Any] = dict(metrics)
    out["configured"] = _buzzsprout_configured()
    out["hosting"] = {"storage": storage.get_storage().name, "shows": store.list_shows()}
    return out


@router.post("/api/analytics/snapshot")
async def analytics_snapshot():
    from services.hosting import analytics

    return await analytics.run_daily_snapshot()


# ── self-hosted shows ─────────────────────────────────────────────────────────

@router.get("/api/hosting/shows")
async def list_shows():
    from services.hosting import store

    return {"shows": store.list_shows()}


@router.post("/api/hosting/shows")
async def create_show(request: Request):
    from services.hosting import store

    body = await _json_body(request)
    if body is None:
        return _bad("Send a JSON object.")
    missing = [k for k in ("slug", "title", "description", "author", "owner_email")
               if not str(body.get(k) or "").strip()]
    if missing:
        return _bad("Missing: " + ", ".join(missing))
    try:
        show = store.create_show(
            body["slug"], body["title"], body["description"], body["author"],
            body["owner_email"],
            language=body.get("language") or "en",
            category=body.get("category") or "Business",
            explicit=bool(body.get("explicit", False)),
            artwork_path=body.get("artwork_path"),
            is_test=bool(body.get("is_test", True)),
        )
    except ValueError as exc:
        return _bad(str(exc))
    return show


@router.get("/api/hosting/shows/{slug}")
async def get_show(slug: str):
    from services.hosting import store

    show = store.get_show(slug)
    if not show:
        return _bad("No show with that slug.", 404)
    return {"show": show, "episodes": store.list_episodes(slug)}


@router.post("/api/hosting/shows/{slug}/episodes")
async def add_episode(slug: str, request: Request):
    from services.hosting import store

    if not store.get_show(slug):
        return _bad("No show with that slug.", 404)
    body = await _json_body(request)
    if body is None:
        return _bad("Send a JSON object.")
    title = str(body.get("title") or "").strip()
    audio = str(body.get("audio_path") or "").strip()
    if not title or not audio:
        return _bad("Title and audio_path are required.")
    raw = Path(audio)
    candidate = raw if raw.is_absolute() else ROOT / raw
    resolved = candidate.resolve()
    if not _inside(resolved, DATA_DIR.resolve()):
        return _bad("audio_path must live inside the data/ directory.")
    ep_num = body.get("episode_number")
    try:
        ep = store.add_episode(
            slug, title, str(body.get("description") or ""), str(resolved),
            pub_date=body.get("pub_date"),
            episode_number=int(ep_num) if ep_num not in (None, "") else None,
        )
    except (ValueError, TypeError) as exc:
        return _bad(str(exc))
    return ep


@router.post("/api/hosting/shows/{slug}/publish")
async def publish_show(slug: str):
    from services.hosting import store

    if not store.get_show(slug):
        return _bad("No show with that slug.", 404)
    try:
        return store.publish_feed(slug)
    except ValueError as exc:
        return _bad(str(exc))


@router.get("/api/hosting/shows/{slug}/validate")
async def validate_show(slug: str):
    from services.hosting import feed, storage, store

    if not store.get_show(slug):
        return _bad("No show with that slug.", 404)
    backend = storage.get_storage()
    key = "%s/feed.xml" % slug
    feed_url = backend.public_url(key)
    if backend.name != "local":
        return {"valid": None, "reason": "remote", "feed_url": feed_url}
    path = PUBLIC_DIR / key
    if not path.is_file():
        return {"valid": False, "errors": ["Feed not published yet."], "feed_url": feed_url}
    errors = feed.validate_feed(path.read_text(encoding="utf-8"))
    return {"valid": not errors, "errors": errors, "feed_url": feed_url}


# ── public files (feed.xml, audio, artwork) ──────────────────────────────────

def _iter_file(path: Path, start: int, length: int, chunk: int = 64 * 1024):
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = length
        while remaining > 0:
            data = fh.read(min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data


@router.api_route("/hosting/public/{path:path}", methods=["GET", "HEAD"])
async def public_file(path: str, request: Request):
    base = PUBLIC_DIR.resolve()
    target = (base / path).resolve()
    if not _inside(target, base) or target == base or not target.is_file():
        return Response("Not found", status_code=404, media_type="text/plain")
    media = _CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
    size = target.stat().st_size
    rng = request.headers.get("range")
    if not rng:
        resp = FileResponse(target, media_type=media)
        resp.headers["accept-ranges"] = "bytes"
        return resp
    # Starlette 0.38 FileResponse ignores Range, so podcast players' seek
    # requests are served here. Single range only — that's what players send.
    m = _RANGE_RE.match(rng.strip())
    if not m or (not m.group(1) and not m.group(2)):
        return Response(status_code=416, headers={"content-range": "bytes */%d" % size})
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
    else:
        start = max(size - int(m.group(2)), 0)
        end = size - 1
    end = min(end, size - 1)
    if start >= size or start > end:
        return Response(status_code=416, headers={"content-range": "bytes */%d" % size})
    length = end - start + 1
    headers = {
        "content-range": "bytes %d-%d/%d" % (start, end, size),
        "accept-ranges": "bytes",
        "content-length": str(length),
    }
    if request.method == "HEAD":
        return Response(status_code=206, headers=headers, media_type=media)
    return StreamingResponse(_iter_file(target, start, length), status_code=206,
                             headers=headers, media_type=media)
