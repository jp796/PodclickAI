"""
Show schedules: a planned run of daily-show episodes lined up on the Content Board.

A schedule is a JSON file in shows/ (e.g. shows/success_agent_daily.json). It is
exported from the REOS repo (scripts/podclick/calendar.ts, via
`bun run scripts/podclick/export-schedule.ts <this repo>/shows/success_agent_daily.json`),
which stays the source of truth: edit there, re-export, re-import.

Importing creates one draft Post (bucket='podcast') per episode at the episode's
publish time. It only adds what is missing, so it is safe to run again after the
schedule changes: an episode is "already there" when a podcast post on the same
local date mentions the show name, even if its caption was reworked by hand.

The RE Daily Brief generator reads the planned episode for its date, so the
script it drafts follows the plan instead of a generic topic.
"""
import json
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover — Python 3.9+ ships zoneinfo
    from backports.zoneinfo import ZoneInfo  # type: ignore

SHOWS_DIR = Path(__file__).resolve().parent.parent / "shows"
DEFAULT_SLUG = "success_agent_daily"

_REQUIRED_EPISODE_KEYS = ("episode", "date", "title", "main_event", "do_this_today")


class ScheduleError(ValueError):
    pass


def available_schedules() -> List[str]:
    return sorted(p.stem for p in SHOWS_DIR.glob("*.json"))


def load_schedule(slug: str = DEFAULT_SLUG) -> Dict:
    """Load and check a schedule file. Raises ScheduleError when it's missing or malformed."""
    if not slug or "/" in slug or "\\" in slug or slug.startswith("."):
        raise ScheduleError("Unknown show schedule.")
    path = SHOWS_DIR / (slug + ".json")
    if not path.is_file():
        raise ScheduleError("No show schedule named %r. Available: %s" % (slug, ", ".join(available_schedules()) or "none"))
    try:
        data = json.loads(path.read_text())
    except ValueError as exc:
        raise ScheduleError("Show schedule %r is not valid JSON: %s" % (slug, exc))
    return check_schedule(data)


def check_schedule(data: Dict) -> Dict:
    if not isinstance(data, dict) or not data.get("show"):
        raise ScheduleError("Show schedule needs a 'show' name.")
    episodes = data.get("episodes")
    if not isinstance(episodes, list) or not episodes:
        raise ScheduleError("Show schedule has no episodes.")
    try:
        ZoneInfo(data.get("timezone") or "UTC")
    except Exception:
        raise ScheduleError("Unknown timezone %r." % data.get("timezone"))
    _parse_time(data.get("publish_time") or "06:00")
    seen = set()
    for ep in episodes:
        missing = [k for k in _REQUIRED_EPISODE_KEYS if not ep.get(k)]
        if missing:
            raise ScheduleError("Episode %r is missing %s." % (ep.get("episode"), ", ".join(missing)))
        try:
            date.fromisoformat(ep["date"])
        except ValueError:
            raise ScheduleError("Episode %s has a bad date %r." % (ep["episode"], ep["date"]))
        if ep["date"] in seen:
            raise ScheduleError("Two episodes share the date %s." % ep["date"])
        seen.add(ep["date"])
    return data


def _parse_time(value: str) -> time:
    try:
        hh, mm = value.split(":")
        return time(int(hh), int(mm))
    except Exception:
        raise ScheduleError("publish_time must look like 06:00, got %r." % value)


def episode_for_date(schedule: Dict, day: str) -> Optional[Dict]:
    for ep in schedule["episodes"]:
        if ep["date"] == day:
            return ep
    return None


def scheduled_at_utc(schedule: Dict, day: str) -> datetime:
    """The episode's publish moment (schedule timezone) as an aware UTC datetime."""
    tz = ZoneInfo(schedule.get("timezone") or "UTC")
    t = _parse_time(schedule.get("publish_time") or "06:00")
    local = datetime.combine(date.fromisoformat(day), t, tzinfo=tz)
    return local.astimezone(timezone.utc)


def local_date_of(schedule: Dict, when: datetime) -> str:
    """The schedule-timezone date of a stored timestamp (naive values are treated as UTC)."""
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(ZoneInfo(schedule.get("timezone") or "UTC")).date().isoformat()


def episode_heading(schedule: Dict, ep: Dict) -> str:
    return "%s · Ep %s — %s" % (schedule["show"], ep["episode"], ep["title"])


def caption_for(schedule: Dict, ep: Dict) -> str:
    """The draft post's base caption: the plan for that episode, readable on the board."""
    parts = ["🎙️ " + episode_heading(schedule, ep)]
    if ep.get("segment"):
        parts.append(ep["segment"])
    parts.append("")
    parts.append("Main Event: " + ep["main_event"])
    if ep.get("headlines"):
        parts.append("Headlines to check: " + "; ".join(ep["headlines"]))
    parts.append("Do This Today: " + ep["do_this_today"])
    if ep.get("anchors"):
        parts.append("Dates to verify: " + "; ".join(ep["anchors"]))
    if ep.get("evergreen"):
        parts.append("Holiday episode: produce it ahead of time.")
    return "\n".join(parts)


def brief_focus(schedule: Dict, ep: Dict) -> str:
    """Seed for the RE Daily Brief generator: this episode's plan, not a generic topic."""
    lines = [
        "Episode %s of %s (%s): \"%s\"." % (ep["episode"], schedule["show"], ep.get("segment") or "daily brief", ep["title"]),
        "Main segment brief: " + ep["main_event"],
    ]
    if ep.get("headlines"):
        lines.append("Headlines to cover besides the usual rates, housing, industry and AI news: " + "; ".join(ep["headlines"]) + ".")
    lines.append("The tactical takeaway (Do This Today): " + ep["do_this_today"])
    if ep.get("anchors"):
        lines.append("Dated events this depends on (treat anything marked verify as unconfirmed): " + "; ".join(ep["anchors"]) + ".")
    return "\n".join(lines)


def plan_import(
    schedule: Dict,
    existing: Iterable[Tuple[Optional[datetime], Optional[str]]],
    from_date: Optional[str] = None,
) -> Tuple[List[Dict], List[Dict]]:
    """
    Decide which episodes to create. `existing` is (scheduled_at, base_caption) for the
    location's podcast posts. Returns (to_create, skipped); each skipped item says why.
    """
    show = schedule["show"].lower()
    taken = set()
    for when, caption in existing:
        if when is not None and show in (caption or "").lower():
            taken.add(local_date_of(schedule, when))
    to_create, skipped = [], []
    for ep in schedule["episodes"]:
        if from_date and ep["date"] < from_date:
            skipped.append({"episode": ep["episode"], "date": ep["date"], "reason": "in the past"})
        elif ep["date"] in taken:
            skipped.append({"episode": ep["episode"], "date": ep["date"], "reason": "already on the board"})
        else:
            to_create.append(ep)
    return to_create, skipped


def summary(schedule: Dict) -> Dict:
    eps = schedule["episodes"]
    return {
        "show": schedule["show"],
        "feed": schedule.get("feed"),
        "cadence": schedule.get("cadence"),
        "episodes": len(eps),
        "first_date": eps[0]["date"],
        "last_date": eps[-1]["date"],
        "publish_time": schedule.get("publish_time") or "06:00",
        "timezone": schedule.get("timezone") or "UTC",
        "bench": len(schedule.get("bench") or []),
    }
