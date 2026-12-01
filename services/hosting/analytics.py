"""
Podcast analytics data layer.

Buzzsprout returns a cumulative `total_plays` per episode with no history, so we
snapshot it daily to disk and derive trends from the differences between days.
OP3 (op3.dev) is an optional second source for the self-hosted test feed.

Buzzsprout is only ever called with GET from this module.
"""
import json
import os
import statistics
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

BUZZSPROUT_BASE = "https://www.buzzsprout.com/api"
OP3_BASE = "https://op3.dev/api/1"
DEFAULT_BASE_DIR = os.path.join("data", "hosting")
DEFAULT_CPM = {"preroll": 18.0, "midroll": 25.0, "postroll": 10.0}
EPISODE_MILESTONES = [10, 25, 50, 75, 100, 150, 200, 250, 300, 400, 500, 750, 1000]


# -- Fetch -------------------------------------------------------------------

def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_episode(ep: dict) -> dict:
    published = ep.get("published_at")
    raw_duration = ep.get("duration_seconds", ep.get("duration"))
    return {
        "id": ep.get("id"),
        "title": ep.get("title") or "",
        "episode_number": ep.get("episode_number"),
        "published_at": str(published) if published else None,
        "duration_seconds": _to_int(raw_duration, 0),
        # Buzzsprout docs name the counter `total_downloads`; accept either.
        "total_plays": _to_int(
            ep.get("total_plays") if ep.get("total_plays") is not None
            else ep.get("total_downloads"), 0),
        "audio_url": ep.get("audio_url"),
    }


async def fetch_buzzsprout_episodes(api_key: str, podcast_id: str, client=None) -> List[dict]:
    """GET all episodes from Buzzsprout and normalize them. Raises RuntimeError on non-200."""
    url = f"{BUZZSPROUT_BASE}/{podcast_id}/episodes.json"
    headers = {"Authorization": f"Token token={api_key}"}
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=30.0)
    try:
        resp = await client.get(url, headers=headers, timeout=30.0)
    finally:
        if own_client:
            await client.aclose()
    if resp.status_code != 200:
        raise RuntimeError(f"Buzzsprout episodes request failed: HTTP {resp.status_code}")
    data = resp.json()
    if not isinstance(data, list):
        raise RuntimeError("Buzzsprout episodes response was not a list")
    return [_normalize_episode(ep) for ep in data if isinstance(ep, dict)]


# -- Snapshots ---------------------------------------------------------------

def _snapshot_dir(source: str, base_dir: Optional[str]) -> Path:
    return Path(base_dir or DEFAULT_BASE_DIR) / "analytics" / "snapshots" / source


def record_snapshot(
    episodes: List[dict],
    source: str = "buzzsprout",
    day: Optional[str] = None,
    base_dir: Optional[str] = None,
) -> dict:
    """Write a day's snapshot atomically (tmp + os.replace). Same-day rerun overwrites."""
    day = day or date.today().isoformat()
    folder = _snapshot_dir(source, base_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day}.json"
    payload = {"day": day, "source": source, "episodes": list(episodes)}
    fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=f".{day}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(payload, fh, indent=2)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return {
        "source": source,
        "day": day,
        "episode_count": len(episodes),
        "total_plays": sum(_to_int(e.get("total_plays")) for e in episodes),
        "path": str(path),
    }


def load_snapshots(source: str = "buzzsprout", base_dir: Optional[str] = None) -> List[dict]:
    """All snapshots for a source, oldest first. Unreadable files are skipped."""
    folder = _snapshot_dir(source, base_dir)
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("*.json")):
        try:
            day = path.stem
            date.fromisoformat(day)
            data = json.loads(path.read_text())
            episodes = data.get("episodes") if isinstance(data, dict) else None
            if not isinstance(episodes, list):
                continue
            out.append({"day": day, "episodes": episodes})
        except Exception:
            continue
    out.sort(key=lambda s: s["day"])
    return out


# -- Metrics (pure, no I/O) --------------------------------------------------

def _parse_day(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date()
        except ValueError:
            return None


def _percentile(values: List[int], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * pct
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return float(s[lo] + (s[hi] - s[lo]) * (k - lo))


def _snapshot_total(snap: dict) -> int:
    return sum(_to_int(e.get("total_plays")) for e in snap.get("episodes", []))


def _closest_snapshot_at_least(snapshots: List[dict], latest_day: date, days: int) -> Optional[dict]:
    """Snapshot closest to latest_day - days, among snapshots at least `days` old."""
    target = latest_day - timedelta(days=days)
    best = None
    best_dist = None
    for s in snapshots:
        d = _parse_day(s.get("day"))
        if d is None or (latest_day - d).days < days:
            continue
        dist = abs((d - target).days)
        if best_dist is None or dist < best_dist:
            best, best_dist = s, dist
    return best


def compute_metrics(
    snapshots: List[dict], cpm: Optional[dict] = None, today: Optional[str] = None
) -> dict:
    rates = dict(DEFAULT_CPM)
    if cpm:
        rates.update({k: float(v) for k, v in cpm.items()})
    snaps = sorted(
        [s for s in (snapshots or []) if _parse_day(s.get("day"))], key=lambda s: str(s["day"])
    )
    latest = snaps[-1] if snaps else None
    latest_day = _parse_day(latest["day"]) if latest else None
    today_d = _parse_day(today) or latest_day or date.today()
    episodes_now = latest.get("episodes", []) if latest else []

    snap7 = _closest_snapshot_at_least(snaps, latest_day, 7) if latest_day else None
    snap30 = _closest_snapshot_at_least(snaps, latest_day, 30) if latest_day else None

    def _by_id(snap: Optional[dict]) -> Optional[Dict[Any, int]]:
        if snap is None:
            return None
        return {e.get("id"): _to_int(e.get("total_plays")) for e in snap.get("episodes", [])}

    prev7, prev30 = _by_id(snap7), _by_id(snap30)
    total_now = _snapshot_total(latest) if latest else 0

    episodes_out = []
    for e in episodes_now:
        plays = _to_int(e.get("total_plays"))
        pub = _parse_day(e.get("published_at"))
        episodes_out.append({
            "id": e.get("id"),
            "title": e.get("title"),
            "episode_number": e.get("episode_number"),
            "published_at": e.get("published_at"),
            "total_plays": plays,
            "plays_7d": None if prev7 is None else plays - prev7.get(e.get("id"), 0),
            "plays_30d": None if prev30 is None else plays - prev30.get(e.get("id"), 0),
            "age_days": (today_d - pub).days if pub else None,
        })
    episodes_out.sort(key=lambda e: e["published_at"] or "", reverse=True)

    plays_list = [e["total_plays"] for e in episodes_out]
    best = max(episodes_out, key=lambda e: e["total_plays"]) if episodes_out else None
    median_all = float(statistics.median(plays_list)) if plays_list else 0.0

    trend = []
    prev_total = None
    for s in snaps:
        t = _snapshot_total(s)
        trend.append({"day": s["day"], "total_plays": t,
                      "delta": None if prev_total is None else t - prev_total})
        prev_total = t

    # Sponsor value
    mature = [e["total_plays"] for e in episodes_out
              if e["age_days"] is not None and e["age_days"] >= 30]
    if mature:
        basis = float(statistics.median(mature))
        note = f"median plays of {len(mature)} episodes at least 30 days old"
    elif plays_list:
        basis = median_all
        note = "no episodes 30+ days old; using median of all episodes"
    else:
        basis = 0.0
        note = "no episodes"
    per_ep = {slot: round(basis / 1000.0 * rates.get(slot, 0.0), 2)
              for slot in ("preroll", "midroll", "postroll")}
    recent = sum(1 for e in episodes_out
                 if e["age_days"] is not None and 0 <= e["age_days"] < 30)
    per_month = round((per_ep["preroll"] + per_ep["midroll"]) * recent, 2)

    # Milestones
    count = len(episodes_out)
    next_ms = next((m for m in EPISODE_MILESTONES if m > count), None)
    pub_days = sorted(d for d in (_parse_day(e["published_at"]) for e in episodes_out) if d)[-10:]
    gaps = [(b - a).days for a, b in zip(pub_days, pub_days[1:])]
    cadence = float(statistics.median(gaps)) if gaps else None

    return {
        "as_of": latest["day"] if latest else None,
        "snapshot_days": len(snaps),
        "totals": {
            "episodes": count,
            "total_plays": total_now,
            "plays_7d": None if snap7 is None else total_now - _snapshot_total(snap7),
            "plays_30d": None if snap30 is None else total_now - _snapshot_total(snap30),
        },
        "per_episode": {
            "mean": round(statistics.mean(plays_list), 2) if plays_list else 0.0,
            "median": median_all,
            "p75": round(_percentile(plays_list, 0.75), 2),
            "best": {"title": best["title"], "total_plays": best["total_plays"]} if best else None,
        },
        "episodes": episodes_out,
        "trend": trend,
        "sponsor_value": {
            "basis_downloads": basis,
            "basis_note": note,
            "cpm": rates,
            "per_episode": per_ep,
            "per_month": per_month,
        },
        "milestones": {
            "episodes_published": count,
            "next_episode_milestone": next_ms,
            "publishing_cadence_days": cadence,
        },
    }


# -- Daily job ---------------------------------------------------------------

async def run_daily_snapshot(base_dir: Optional[str] = None, client=None) -> dict:
    """Fetch Buzzsprout + record today's snapshot. Never raises; never leaks secrets."""
    try:
        import config
        api_key = getattr(config.settings, "buzzsprout_api_key", "") or ""
        podcast_id = getattr(config.settings, "buzzsprout_podcast_id", "") or ""
    except Exception:
        return {"ok": False, "reason": "settings_unavailable"}
    if not api_key or not podcast_id:
        return {"ok": False, "reason": "buzzsprout_not_configured"}
    try:
        episodes = await fetch_buzzsprout_episodes(api_key, podcast_id, client=client)
        result = record_snapshot(episodes, source="buzzsprout", base_dir=base_dir)
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}".replace(api_key, "***")[:200]
        return {"ok": False, "reason": reason}
    return {"ok": True, **result}


# -- OP3 (optional) ----------------------------------------------------------

async def fetch_op3_downloads(show_uuid: str, token: str, client=None, days: int = 30) -> dict:
    """Best-effort OP3 show download counts.

    Endpoint per op3.dev/api/docs (bearer token required); not exercised live. `days` is
    accepted for future use; the query currently uses OP3's default window.
    """
    url = f"{OP3_BASE}/queries/show-download-counts"
    own_client = client is None
    try:
        if own_client:
            client = httpx.AsyncClient(timeout=30.0)
        resp = await client.get(url, params={"showUuid": show_uuid},
                                headers={"Authorization": f"Bearer {token}"}, timeout=30.0)
        if resp.status_code != 200:
            return {"ok": False, "reason": f"op3_http_{resp.status_code}"}
        return resp.json()
    except Exception as exc:
        return {"ok": False, "reason": f"op3_error: {type(exc).__name__}"}
    finally:
        if own_client and client is not None:
            await client.aclose()
