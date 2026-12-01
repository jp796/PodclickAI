"""JSON file store for hosted shows and episodes, plus feed publishing."""
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from config import settings
from services.hosting.feed import render_feed, validate_feed
from services.hosting.storage import DEFAULT_BASE_DIR, get_storage

SLUG_RE = re.compile(r"^[a-z0-9-]{2,60}$")
AUDIO_CACHE = "public, max-age=31536000, immutable"
FEED_CACHE = "public, max-age=600"
FEED_TYPE = "application/rss+xml; charset=utf-8"
OP3_PREFIX = "https://op3.dev/e/"
IMAGE_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _base(base_dir: Optional[str]) -> str:
    return base_dir or DEFAULT_BASE_DIR


def _shows_dir(base_dir: Optional[str]) -> str:
    return os.path.join(_base(base_dir), "shows")


def _check_slug(slug: str) -> str:
    if not isinstance(slug, str) or not SLUG_RE.match(slug):
        raise ValueError("Invalid show slug %r: use 2-60 lowercase letters, digits or hyphens." % (slug,))
    return slug


def _path(slug: str, base_dir: Optional[str]) -> str:
    return os.path.join(_shows_dir(base_dir), _check_slug(slug) + ".json")


def _load(slug: str, base_dir: Optional[str]) -> Optional[dict]:
    path = _path(slug, base_dir)
    if not os.path.exists(path):
        return None
    with open(path) as stream:
        return json.load(stream)


def _write(slug: str, record: dict, base_dir: Optional[str]) -> None:
    directory = _shows_dir(base_dir)
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".show-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, _path(slug, base_dir))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _public_show(record: dict) -> dict:
    return {k: v for k, v in record.items() if k != "episodes"}


def probe_duration(path: str) -> Optional[int]:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, timeout=60,
        )
        return int(round(float(result.stdout.strip())))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _normalize_pub_date(value) -> str:
    if value is None:
        return _now()
    parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def create_show(slug, title, description, author, owner_email, language="en", category="Business",
                explicit=False, artwork_path=None, is_test=True, base_dir=None) -> dict:
    _check_slug(slug)
    if _load(slug, base_dir) is not None:
        raise ValueError("Show %r already exists." % slug)
    storage = get_storage(base_dir)
    artwork_url = ""
    if artwork_path:
        ext = os.path.splitext(artwork_path)[1].lstrip(".").lower() or "jpg"
        key = "%s/artwork.%s" % (slug, ext)
        storage.put_file(key, artwork_path, IMAGE_TYPES.get(ext, "application/octet-stream"), FEED_CACHE)
        artwork_url = storage.public_url(key)
    record = {
        "slug": slug, "title": title, "description": description, "author": author,
        "owner_email": owner_email, "language": language, "category": category,
        "explicit": bool(explicit), "artwork_url": artwork_url, "is_test": bool(is_test),
        "podcast_guid": str(uuid.uuid4()), "feed_url": storage.public_url("%s/feed.xml" % slug),
        "created_at": _now(), "episodes": [],
    }
    _write(slug, record, base_dir)
    return _public_show(record)


def get_show(slug, base_dir=None) -> Optional[dict]:
    record = _load(slug, base_dir)
    return _public_show(record) if record else None


def list_shows(base_dir=None) -> List[dict]:
    directory = _shows_dir(base_dir)
    if not os.path.isdir(directory):
        return []
    shows = []
    for name in sorted(os.listdir(directory)):
        if name.endswith(".json") and not name.startswith("."):
            record = _load(name[:-5], base_dir)
            if record:
                shows.append(_public_show(record))
    return shows


def add_episode(slug, title, description, audio_path, pub_date=None, episode_number=None, guid=None,
                duration_seconds=None, base_dir=None) -> dict:
    record = _load(slug, base_dir)
    if record is None:
        raise ValueError("Show %r does not exist." % slug)
    if not os.path.isfile(audio_path):
        raise ValueError("Audio file not found: %s" % audio_path)
    guid = guid or str(uuid.uuid4())
    if any(e["guid"] == guid for e in record["episodes"]):
        raise ValueError("Episode guid %r already exists in show %r." % (guid, slug))
    storage = get_storage(base_dir)
    key = "%s/episodes/%s.mp3" % (slug, guid)
    storage.put_file(key, audio_path, "audio/mpeg", AUDIO_CACHE)
    if duration_seconds is None:
        duration_seconds = probe_duration(audio_path)
    episode = {
        "guid": guid, "title": title, "description": description,
        "episode_number": int(episode_number) if episode_number is not None else None,
        "pub_date": _normalize_pub_date(pub_date), "audio_url": storage.public_url(key),
        "audio_bytes": os.path.getsize(audio_path),
        "duration_seconds": int(duration_seconds) if duration_seconds is not None else None,
        "created_at": _now(),
    }
    record["episodes"].append(episode)
    _write(slug, record, base_dir)
    return dict(episode)


def list_episodes(slug, base_dir=None) -> List[dict]:
    record = _load(slug, base_dir)
    if record is None:
        raise ValueError("Show %r does not exist." % slug)
    return [dict(e) for e in record["episodes"]]


def publish_feed(slug, base_dir=None) -> dict:
    record = _load(slug, base_dir)
    if record is None:
        raise ValueError("Show %r does not exist." % slug)
    prefix = OP3_PREFIX if getattr(settings, "op3_prefix_enabled", False) is True else ""
    xml = render_feed(_public_show(record), record["episodes"], tracking_prefix=prefix)
    errors = validate_feed(xml)
    if errors:
        raise ValueError("Feed for %r is invalid: %s" % (slug, "; ".join(errors)))
    data = xml.encode("utf-8")
    storage = get_storage(base_dir)
    key = "%s/feed.xml" % slug
    storage.put_bytes(key, data, FEED_TYPE, FEED_CACHE)
    return {
        "feed_url": storage.public_url(key), "episode_count": xml.count("<item>"),
        "bytes": len(data), "storage": storage.name, "published_at": _now(),
    }
