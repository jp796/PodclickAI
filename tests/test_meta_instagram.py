"""Instagram through JP's own Meta app: client, token store, queue, publisher, adapter.

No network: Meta is an httpx.MockTransport that records every request.
"""
import asyncio
import json
import logging
import os
import stat
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs

import httpx
import pytest

from services import ig_queue, meta_instagram as meta
from services.meta_adapter import MetaInstagramAdapter
from services.social_service import SocialAuthError, SocialPublishError

TOKEN = "IGAAtestTOKEN1234567890secret"
UID = "17841472798019891"
VIDEO = "https://assets.cdn.filesafe.space/loc/story1_reel.mp4"
UTC = timezone.utc


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(meta, "TOKEN_FILE", tmp_path / "meta_instagram.json")
    monkeypatch.setattr(ig_queue, "QUEUE_FILE", tmp_path / "ig_queue.json")
    monkeypatch.setattr(ig_queue, "LOCK_FILE", tmp_path / "ig_queue.lock")
    monkeypatch.setattr(meta, "_seed_token", lambda: "")
    return tmp_path


class FakeMeta:
    """Records requests; answers like graph.instagram.com."""

    def __init__(self, statuses=("IN_PROGRESS", "FINISHED"), publish_error=None, create_error=None):
        self.requests = []
        self.statuses = list(statuses)
        self.publish_error = publish_error
        self.create_error = create_error
        self.refreshed_to = "IGAAnewTOKEN0987654321secret"

    def handler(self, req: httpx.Request) -> httpx.Response:
        body = parse_qs(req.content.decode()) if req.content else {}
        q = dict(req.url.params)
        self.requests.append((req.method, req.url.path, q, {k: v[0] for k, v in body.items()}))
        path = req.url.path
        if path.endswith("/me"):
            return httpx.Response(200, json={"user_id": UID, "username": "theaiagentjp",
                                             "account_type": "BUSINESS"})
        if path.endswith(f"/{UID}/media"):
            if self.create_error:
                return httpx.Response(400, json={"error": {"message": self.create_error, "code": 9004}})
            return httpx.Response(200, json={"id": "C1"})
        if path.endswith("/C1"):
            code = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return httpx.Response(200, json={"status_code": code, "status": "bad codec" if code == "ERROR" else ""})
        if path.endswith(f"/{UID}/media_publish"):
            if self.publish_error:
                return httpx.Response(500, json={"error": {"message": self.publish_error}})
            return httpx.Response(200, json={"id": "M1"})
        if path.endswith("/refresh_access_token"):
            return httpx.Response(200, json={"access_token": self.refreshed_to, "expires_in": 5183944})
        return httpx.Response(404, json={"error": {"message": "unknown path"}})

    def client(self, **kw):
        async def nosleep(_):
            return None
        kw.setdefault("sleep", nosleep)
        return meta.InstagramClient(TOKEN, UID, transport=httpx.MockTransport(self.handler), **kw)

    def calls(self, suffix):
        return [r for r in self.requests if r[1].endswith(suffix)]


# ── client ───────────────────────────────────────────────────────────────────

def test_reel_container_carries_the_ai_label_and_publishes_when_finished():
    fake = FakeMeta()
    c = fake.client()
    cid = run(c.create_reel(VIDEO, "Fig and Olive is taking over", ai_generated=True))
    run(c.wait_ready(cid))
    assert run(c.publish(cid)) == "M1"
    (_, _, _, form), = fake.calls(f"/{UID}/media")
    assert form["media_type"] == "REELS" and form["video_url"] == VIDEO
    assert form["is_ai_generated"] == "true" and form["share_to_feed"] == "true"
    assert form["caption"] == "Fig and Olive is taking over"
    assert len(fake.calls("/C1")) == 2                      # polled until FINISHED
    (_, _, _, pub), = fake.calls("/media_publish")
    assert pub["creation_id"] == "C1"


def test_non_ai_reel_omits_the_flag():
    fake = FakeMeta()
    run(fake.client().create_reel(VIDEO, "slideshow", ai_generated=False))
    (_, _, _, form), = fake.calls(f"/{UID}/media")
    assert "is_ai_generated" not in form


def test_caption_is_capped_at_instagrams_limit():
    fake = FakeMeta()
    run(fake.client().create_reel(VIDEO, "x" * 3000, ai_generated=False))
    assert len(fake.calls(f"/{UID}/media")[0][3]["caption"]) == 2200


@pytest.mark.parametrize("status", ["ERROR", "EXPIRED"])
def test_failed_container_never_publishes(status):
    fake = FakeMeta(statuses=(status,))
    c = fake.client()
    with pytest.raises(meta.ContainerNotReady, match=status):
        run(c.wait_ready(run(c.create_reel(VIDEO, "c", True))))
    assert fake.calls("/media_publish") == []


def test_container_that_never_finishes_times_out():
    fake = FakeMeta(statuses=("IN_PROGRESS",))
    c = fake.client(poll_timeout=0)
    with pytest.raises(meta.ContainerNotReady, match="still processing"):
        run(c.wait_ready("C1"))


def test_errors_and_logs_never_contain_the_token(caplog):
    caplog.set_level(logging.DEBUG)
    fake = FakeMeta(create_error=f"bad request for token {TOKEN}")
    with pytest.raises(meta.MetaError) as e:
        run(fake.client().create_reel(VIDEO, "c", True))
    assert TOKEN not in str(e.value) and "[token]" in str(e.value)
    assert TOKEN not in caplog.text

    def boom(req):
        raise httpx.ConnectError(f"failed {req.url}")
    c = meta.InstagramClient(TOKEN, UID, transport=httpx.MockTransport(boom))
    with pytest.raises(meta.MetaError) as e2:
        run(c.me())
    assert TOKEN not in str(e2.value)


def test_token_goes_in_the_body_for_posts_and_the_query_for_gets():
    fake = FakeMeta()
    c = fake.client()
    run(c.create_reel(VIDEO, "c", True))
    run(c.container_status("C1"))
    (_, _, q, form), = fake.calls(f"/{UID}/media")
    assert form["access_token"] == TOKEN and "access_token" not in q
    assert fake.calls("/C1")[0][2]["access_token"] == TOKEN


# ── token store + refresh ────────────────────────────────────────────────────

def test_token_file_is_private_and_seeded_from_env(monkeypatch):
    monkeypatch.setattr(meta, "_seed_token", lambda: TOKEN)
    rec = meta.load_token()
    assert rec["access_token"] == TOKEN and rec["source"] == "env"
    assert stat.S_IMODE(os.stat(meta.TOKEN_FILE).st_mode) == 0o600
    assert meta.configured()


def test_not_configured_without_a_token():
    assert meta.load_token() is None and not meta.configured()


def _store(saved_days_ago, refreshed_days_ago=None, expires_in_days=None):
    now = datetime.now(UTC)
    meta.save_token({"access_token": TOKEN, "user_id": UID, "username": "theaiagentjp",
                     "saved_at": (now - timedelta(days=saved_days_ago)).isoformat(),
                     "refreshed_at": ((now - timedelta(days=refreshed_days_ago)).isoformat()
                                      if refreshed_days_ago is not None else None),
                     "expires_at": ((now + timedelta(days=expires_in_days)).isoformat()
                                    if expires_in_days is not None else None)})


def test_refresh_waits_a_week_then_stores_the_new_token():
    fake = FakeMeta()
    _store(saved_days_ago=0.5)
    assert run(meta.refresh_if_due(fake.client())) is None
    assert fake.calls("/refresh_access_token") == []        # under 24h old: Meta refuses
    _store(saved_days_ago=3)
    run(meta.refresh_if_due(fake.client()))
    assert fake.calls("/refresh_access_token") == []        # not a week yet
    _store(saved_days_ago=8)
    assert run(meta.refresh_if_due(fake.client())) is None
    rec = json.loads(meta.TOKEN_FILE.read_text())
    assert rec["access_token"] == fake.refreshed_to and rec["refreshed_at"] and rec["expires_at"]
    assert stat.S_IMODE(os.stat(meta.TOKEN_FILE).st_mode) == 0o600


def test_refresh_failure_near_expiry_is_surfaced():
    def fail(req):
        return httpx.Response(400, json={"error": {"message": "Session has expired"}})
    _store(saved_days_ago=50, expires_in_days=5)
    c = meta.InstagramClient(TOKEN, UID, transport=httpx.MockTransport(fail))
    warn = run(meta.refresh_if_due(c))
    assert warn and "expires soon" in warn and TOKEN not in warn


# ── queue ────────────────────────────────────────────────────────────────────

def test_publish_time_is_10am_central_in_winter_and_summer():
    assert ig_queue.publish_time(date(2026, 12, 9)) == datetime(2026, 12, 9, 16, 0, tzinfo=UTC)
    assert ig_queue.publish_time(date(2026, 7, 9)) == datetime(2026, 7, 9, 15, 0, tzinfo=UTC)


def _q(key="job1:1:instagram", at=None, ai=True):
    at = at or datetime.now(UTC) - timedelta(minutes=1)
    return ig_queue.enqueue(key=key, caption="Fig and Olive\nmore", video_url=VIDEO, ai_generated=ai,
                            publish_at=at, job_id="job1", story=1)


def test_enqueue_is_idempotent_on_its_key():
    a = _q()
    b = _q()
    assert a["id"] == b["id"] and len(ig_queue.items()) == 1


def test_booked_dates_are_central_days():
    _q(at=ig_queue.publish_time(date(2026, 12, 9)))
    assert ig_queue.booked_dates() == {date(2026, 12, 9)}


def test_publisher_posts_only_due_items_with_the_label():
    fake = FakeMeta()
    due = _q("a", ai=True)
    later = _q("b", at=datetime.now(UTC) + timedelta(days=1), ai=False)
    out = run(ig_queue.publish_due(fake.client()))
    assert [i["id"] for i in out["published"]] == [due["id"]]
    by_id = {i["id"]: i for i in ig_queue.items()}
    assert by_id[due["id"]]["status"] == "published" and by_id[due["id"]]["media_id"] == "M1"
    assert by_id[due["id"]]["creation_id"] == "C1"
    assert by_id[later["id"]]["status"] == "queued"
    assert fake.calls(f"/{UID}/media")[0][3]["is_ai_generated"] == "true"


def test_second_run_does_not_publish_again():
    fake = FakeMeta()
    _q()
    run(ig_queue.publish_due(fake.client()))
    run(ig_queue.publish_due(fake.client()))
    assert len(fake.calls("/media_publish")) == 1


def test_container_failure_is_failed_and_alerted_not_retried():
    fake = FakeMeta(statuses=("ERROR",))
    alerts = []

    async def notify(t):
        alerts.append(t)
    it = _q()
    out = run(ig_queue.publish_due(fake.client(), notify=notify))
    assert out["failed"][0]["id"] == it["id"]
    assert ig_queue.items()[0]["status"] == "failed" and "ERROR" in ig_queue.items()[0]["error"]
    assert alerts and "nothing went out" in alerts[0]
    run(ig_queue.publish_due(fake.client()))
    assert len(fake.calls(f"/{UID}/media")) == 1           # no automatic retry


def test_error_during_publish_is_needs_review_not_failed():
    fake = FakeMeta(publish_error="An unknown error occurred")
    alerts = []

    async def notify(t):
        alerts.append(t)
    _q()
    out = run(ig_queue.publish_due(fake.client(), notify=notify))
    assert out["needs_review"] and ig_queue.items()[0]["status"] == "needs_review"
    assert "check the account" in alerts[0]


def test_more_than_a_day_late_is_skipped_not_posted():
    fake = FakeMeta()
    alerts = []

    async def notify(t):
        alerts.append(t)
    _q(at=datetime.now(UTC) - timedelta(hours=30))
    out = run(ig_queue.publish_due(fake.client(), notify=notify))
    assert out["stale"] and ig_queue.items()[0]["status"] == "stale"
    assert fake.calls(f"/{UID}/media") == [] and "late" in alerts[0]


def test_startup_flags_a_post_left_mid_publish():
    it = _q()
    ig_queue._update(it["id"], status="publishing")
    flagged = ig_queue.recover_interrupted()
    assert [f["id"] for f in flagged] == [it["id"]]
    assert ig_queue.items()[0]["status"] == "needs_review"


def test_a_claimed_item_is_not_claimed_twice():
    _q()
    now = datetime.now(UTC)
    first = ig_queue._claim_due(now)["claimed"]
    second = ig_queue._claim_due(now)["claimed"]
    assert len(first) == 1 and second == []


def test_run_is_a_no_op_when_not_connected():
    assert run(ig_queue.run())["skipped"]


def test_queue_file_never_holds_the_token():
    fake = FakeMeta(create_error=f"nope {TOKEN}")
    _store(saved_days_ago=1)
    _q()
    run(ig_queue.publish_due(fake.client()))
    assert TOKEN not in ig_queue.QUEUE_FILE.read_text()


# ── adapter (SocialService) ──────────────────────────────────────────────────

def test_adapter_schedule_queues_with_label_and_dedupes():
    ad = MetaInstagramAdapter(client=FakeMeta().client())
    kw = dict(location_id="loc", platform="instagram", caption="c", account_id="meta",
              scheduled_at="2026-12-09T16:00:00Z", media_urls=[VIDEO],
              platform_specific={"ai_generated": True, "dedupe_key": "j:1:instagram"})
    a = run(ad.schedule(**kw))
    b = run(ad.schedule(**kw))
    assert a == b
    st = run(ad.get_status("loc", a))
    assert st["status"] == "scheduled" and st["ai_generated"] is True
    assert st["publish_at"] == "2026-12-09T16:00:00Z"


def test_adapter_rejects_other_platforms_and_missing_key():
    ad = MetaInstagramAdapter(client=FakeMeta().client())
    with pytest.raises(SocialPublishError):
        run(ad.schedule("loc", "facebook", "c", "meta", "2026-12-09T16:00:00Z", [VIDEO],
                        platform_specific={"dedupe_key": "k"}))
    with pytest.raises(SocialPublishError):
        run(ad.schedule("loc", "instagram", "c", "meta", "2026-12-09T16:00:00Z", [VIDEO]))


def test_adapter_publish_now_and_not_connected():
    fake = FakeMeta()
    assert run(MetaInstagramAdapter(client=fake.client()).publish(
        "loc", "instagram", "c", "meta", [VIDEO], platform_specific={"ai_generated": True})) == "M1"
    with pytest.raises(SocialAuthError):
        run(MetaInstagramAdapter().publish("loc", "instagram", "c", "meta", [VIDEO]))
