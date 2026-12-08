"""Show schedules (shows/*.json) lined up on the Content Board. Pure logic: no database needed."""
from datetime import date, datetime, timezone

import pytest

from services import show_schedule as shows


@pytest.fixture(scope="module")
def sad():
    return shows.load_schedule("success_agent_daily")


def test_success_agent_daily_is_weekdays_only(sad):
    eps = sad["episodes"]
    assert len(eps) == 65
    assert [e["episode"] for e in eps] == list(range(1, 66))
    assert eps[0]["date"] == "2026-12-14" and eps[-1]["date"] == "2027-03-12"
    assert all(date.fromisoformat(e["date"]).weekday() < 5 for e in eps), "weekends are interview days"
    assert all(e["title"] and e["main_event"] and e["do_this_today"] for e in eps)


def test_publish_time_is_6am_mountain(sad):
    # Mountain Standard Time (UTC-7) all winter: 06:00 MT = 13:00 UTC.
    assert shows.scheduled_at_utc(sad, "2026-12-14") == datetime(2026, 12, 14, 13, 0, tzinfo=timezone.utc)


def test_local_date_uses_the_show_timezone(sad):
    # 05:00 UTC on Dec 15 is still the evening of Dec 14 in Denver.
    assert shows.local_date_of(sad, datetime(2026, 12, 15, 5, 0, tzinfo=timezone.utc)) == "2026-12-14"
    assert shows.local_date_of(sad, datetime(2026, 12, 15, 5, 0)) == "2026-12-14"  # naive = UTC


def test_caption_carries_the_plan(sad):
    ep = shows.episode_for_date(sad, "2026-12-14")
    cap = shows.caption_for(sad, ep)
    assert cap.startswith("🎙️ Success Agent Daily · Ep 1 — ")
    assert "Main Event: " in cap and "Do This Today: " in cap
    assert shows.episode_for_date(sad, "2026-12-19") is None  # Saturday


def test_brief_focus_is_the_episode_plan(sad):
    ep = shows.episode_for_date(sad, "2026-12-15")
    focus = shows.brief_focus(sad, ep)
    assert ep["title"] in focus and ep["do_this_today"] in focus


def test_import_adds_only_what_is_missing(sad):
    first = shows.scheduled_at_utc(sad, "2026-12-14")
    second = shows.scheduled_at_utc(sad, "2026-12-15")
    existing = [
        (first, "🎙️ Success Agent Daily · Ep 1 — reworked by hand"),
        (second, "Some other podcast post"),  # not the show: doesn't count
        (None, "Success Agent Daily, undated"),
    ]
    to_create, skipped = shows.plan_import(sad, existing)
    assert [e["date"] for e in to_create][:2] == ["2026-12-15", "2026-12-16"]
    assert skipped == [{"episode": 1, "date": "2026-12-14", "reason": "already on the board"}]
    assert len(to_create) == 64


def test_import_skips_past_episodes(sad):
    to_create, skipped = shows.plan_import(sad, [], from_date="2026-12-16")
    assert to_create[0]["date"] == "2026-12-16"
    assert [s["reason"] for s in skipped] == ["in the past", "in the past"]


def test_second_import_is_a_no_op(sad):
    existing = [(shows.scheduled_at_utc(sad, e["date"]), shows.caption_for(sad, e)) for e in sad["episodes"]]
    to_create, skipped = shows.plan_import(sad, existing)
    assert to_create == [] and len(skipped) == 65


@pytest.mark.parametrize("bad,fragment", [
    ({}, "'show'"),
    ({"show": "X", "episodes": []}, "no episodes"),
    ({"show": "X", "timezone": "Mars/Base", "episodes": [{"episode": 1}]}, "timezone"),
    ({"show": "X", "episodes": [{"episode": 1, "date": "2026-12-14"}]}, "missing"),
    ({"show": "X", "episodes": [
        {"episode": 1, "date": "2026-12-14", "title": "a", "main_event": "b", "do_this_today": "c"},
        {"episode": 2, "date": "2026-12-14", "title": "a", "main_event": "b", "do_this_today": "c"},
    ]}, "share the date"),
])
def test_rejects_malformed_schedules(bad, fragment):
    with pytest.raises(shows.ScheduleError, match=fragment):
        shows.check_schedule(bad)


@pytest.mark.parametrize("slug", ["../config", "nope", ".hidden", ""])
def test_unknown_or_unsafe_slugs(slug):
    with pytest.raises(shows.ScheduleError):
        shows.load_schedule(slug)


def test_routes_registered():
    import main
    paths = {(m, r.path) for r in main.studio_app.routes for m in getattr(r, "methods", set())}
    assert ("GET", "/api/calendar/show-schedule") in paths
    assert ("POST", "/api/calendar/import-show-schedule") in paths


def test_show_schedule_route_reads_the_plan():
    from fastapi.testclient import TestClient
    import main
    client = TestClient(main.studio_app)
    r = client.get("/api/calendar/show-schedule", params={"date": "2026-12-14"})
    assert r.status_code == 200
    body = r.json()
    assert body["schedule"]["episodes"] == 65
    assert body["episode"]["heading"].startswith("Success Agent Daily · Ep 1 — ")
    assert client.get("/api/calendar/show-schedule", params={"date": "2026-12-19"}).json()["episode"] is None
    assert client.get("/api/calendar/show-schedule", params={"slug": "nope"}).status_code == 404
