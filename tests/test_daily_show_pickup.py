"""Daily-show pickup: bucket draft → private Buzzsprout episode → release in the queue.
No network: the bucket, Buzzsprout and the queue are fakes."""
import asyncio
import json
from datetime import datetime, timezone

import pytest

from services import daily_show_pickup as pickup_mod
from services import show_schedule

DAY = "2026-12-14"  # Monday, Ep 1
SAT = "2026-12-12"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(pickup_mod, "STATE_FILE", tmp_path / "daily_show_pickups.json")
    monkeypatch.setattr(pickup_mod, "WORK_DIR", tmp_path / "daily_show")
    monkeypatch.setattr(pickup_mod, "_last_check", None)
    monkeypatch.setenv("PODCLICK_GCS_BUCKET", "sad-test")
    monkeypatch.delenv("PODCLICK_PUBLIC_BASE_URL", raising=False)
    monkeypatch.delenv("PODCLICK_GCS_CREDENTIALS_FILE", raising=False)
    monkeypatch.delenv("PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT", raising=False)
    monkeypatch.delenv("PODCLICK_GCLOUD_PATH", raising=False)
    pickup_mod._impersonated_token.cache_clear()
    monkeypatch.setenv("DAILY_SHOW_PICKUP", "true")
    pickup_mod._busy.clear()


class FakeBucket:
    def __init__(self, files):
        self.files = files  # object path → bytes
        self.calls = []

    async def __call__(self, url, dest):
        self.calls.append(url)
        key = url.split("sad-test/", 1)[1]
        if key not in self.files:
            return None
        if dest is None:
            return self.files[key]
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.files[key])
        return b""


def ready_bucket(day=DAY, built_at="2026-12-14T11:05:00Z"):
    meta = {"built_at": built_at, "title": "Success Agent Daily | Rates hold", "description": "Today we cover rates.\n\nSources\n- Fed: https://example.com/fed\n- NAR: https://example.com/nar", "audio": "episode.mp3"}
    return FakeBucket({"drafts/%s/buzzsprout.json" % day: json.dumps(meta).encode(), "drafts/%s/episode.mp3" % day: b"ID3fakeaudio"})


class FakeBuzzsprout:
    def __init__(self, result=None):
        self.uploads = []
        self.result = result or {"success": True, "episode_id": "991", "url": "https://buzz/991"}

    async def __call__(self, mp3, title, description):
        self.uploads.append((mp3, title, description))
        return self.result


class FakeQueue:
    def __init__(self):
        self.entries = []

    def __call__(self, day, title, buzz_id, when):
        self.entries.append((day, title, buzz_id, when))
        return {"entry_id": "e%d" % len(self.entries)}


def run(coro):
    return asyncio.run(coro)


def early_morning(day=DAY):
    # 04:30 Mountain (11:30 UTC in December)
    return datetime.fromisoformat(day + "T11:30:00+00:00")


def test_ships_ready_episode_privately_and_lines_up_6am_release():
    bucket, buzz, queue = ready_bucket(), FakeBuzzsprout(), FakeQueue()
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=bucket, upload=buzz, queue_release=queue))
    assert r["status"] == "queued"
    assert r["buzzsprout_episode_id"] == "991"
    assert len(buzz.uploads) == 1
    mp3, title, desc = buzz.uploads[0]
    assert title == "Success Agent Daily | Rates hold"
    assert open(mp3, "rb").read() == b"ID3fakeaudio"
    assert '<a href="https://example.com/fed">' in desc and "<ul>" in desc
    (day, _t, buzz_id, when) = queue.entries[0]
    assert (day, buzz_id) == (DAY, "991")
    assert when == show_schedule.scheduled_at_utc(show_schedule.load_schedule(), DAY)  # 06:00 Mountain
    assert when.hour == 13


def test_second_pickup_does_not_upload_twice():
    bucket, buzz, queue = ready_bucket(), FakeBuzzsprout(), FakeQueue()
    run(pickup_mod.pickup(DAY, now=early_morning(), fetch=bucket, upload=buzz, queue_release=queue))
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=bucket, upload=buzz, queue_release=queue))
    assert r["status"] == "already"
    assert len(buzz.uploads) == 1


def test_not_ready_until_the_draft_lands():
    buzz = FakeBuzzsprout()
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=FakeBucket({}), upload=buzz, queue_release=FakeQueue()))
    assert r["status"] == "not_ready"
    assert buzz.uploads == []
    assert pickup_mod.load_state() == {}


def test_late_pickup_releases_in_two_minutes():
    late = datetime(2026, 12, 14, 16, 0, tzinfo=timezone.utc)  # 9:00 Mountain
    queue = FakeQueue()
    run(pickup_mod.pickup(DAY, now=late, fetch=ready_bucket(), upload=FakeBuzzsprout(), queue_release=queue))
    assert (queue.entries[0][3] - late).total_seconds() == 120


def test_failed_upload_is_recorded_and_not_queued():
    queue = FakeQueue()
    buzz = FakeBuzzsprout({"success": False, "error": "Buzzsprout error 500"})
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=ready_bucket(), upload=buzz, queue_release=queue))
    assert r["status"] == "failed" and "500" in r["error"]
    assert queue.entries == []
    assert pickup_mod.load_state()[DAY]["attempts"] == 1


def test_interrupted_upload_is_never_retried_without_force():
    pickup_mod._record(DAY, status="uploading", attempts=1)
    buzz = FakeBuzzsprout()
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=ready_bucket(), upload=buzz, queue_release=FakeQueue()))
    assert r["status"] == "stuck" and buzz.uploads == []
    r = run(pickup_mod.pickup(DAY, force=True, now=early_morning(), fetch=ready_bucket(), upload=buzz, queue_release=FakeQueue()))
    assert r["status"] == "queued" and len(buzz.uploads) == 1


def test_no_episode_on_weekends_and_no_bucket_without_config(monkeypatch):
    assert run(pickup_mod.pickup(SAT, fetch=ready_bucket(SAT)))["status"] == "no_episode"
    monkeypatch.delenv("PODCLICK_GCS_BUCKET")
    assert run(pickup_mod.pickup(DAY, fetch=ready_bucket()))["status"] == "no_bucket"


def test_public_base_url_wins_over_bucket_name(monkeypatch):
    monkeypatch.setenv("PODCLICK_PUBLIC_BASE_URL", "https://cdn.example.com/")
    assert pickup_mod.bucket_base() == "https://cdn.example.com"


def test_tick_only_runs_when_enabled_in_the_morning_window(monkeypatch):
    calls = []

    async def fake_pickup(day, now=None, **_):
        calls.append(day)
        return {"status": "not_ready", "date": day}

    monkeypatch.setattr(pickup_mod, "pickup", fake_pickup)
    run(pickup_mod.tick(datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)))   # 2:00 Mountain: too early
    run(pickup_mod.tick(datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)))  # Saturday
    assert calls == []
    run(pickup_mod.tick(early_morning()))
    run(pickup_mod.tick(early_morning().replace(minute=32)))  # throttled (5 min)
    assert calls == [DAY]
    monkeypatch.setenv("DAILY_SHOW_PICKUP", "false")
    monkeypatch.setattr(pickup_mod, "_last_check", None)
    run(pickup_mod.tick(early_morning().replace(minute=50)))
    assert calls == [DAY]


def test_tick_leaves_a_shipped_or_stuck_day_alone(monkeypatch):
    calls = []

    async def fake_pickup(day, now=None, **_):
        calls.append(day)
        return {"status": "queued", "date": day}

    monkeypatch.setattr(pickup_mod, "pickup", fake_pickup)
    for st in ("queued", "uploading"):
        pickup_mod._record(DAY, status=st)
        monkeypatch.setattr(pickup_mod, "_last_check", None)
        run(pickup_mod.tick(early_morning()))
    assert calls == []


def test_description_html_escapes_and_lists():
    out = pickup_mod.description_html("Rates <up> & homes\n\nChapters\n00:00 Open\n00:40 Headlines")
    assert "Rates &lt;up&gt; &amp; homes" in out
    assert "<p>Chapters<br>00:00 Open<br>00:40 Headlines</p>" in out


def test_old_test_build_is_not_shipped_automatically():
    stale = ready_bucket(built_at="2026-12-10T18:00:00Z")  # Thursday test run
    buzz = FakeBuzzsprout()
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=stale, upload=buzz, queue_release=FakeQueue()))
    assert r["status"] == "not_ready" and "older build" in r["message"]
    assert buzz.uploads == []
    r = run(pickup_mod.pickup(DAY, force=True, now=early_morning(), fetch=stale, upload=buzz, queue_release=FakeQueue()))
    assert r["status"] == "queued" and len(buzz.uploads) == 1


def test_build_without_timestamp_is_accepted():
    r = run(pickup_mod.pickup(DAY, now=early_morning(), fetch=ready_bucket(built_at=None), upload=FakeBuzzsprout(), queue_release=FakeQueue()))
    assert r["status"] == "queued"


def _private_reader(monkeypatch, tmp_path):
    key = tmp_path / "reader.json"
    key.write_text("{}")
    monkeypatch.setenv("PODCLICK_GCS_CREDENTIALS_FILE", str(key))
    calls = []

    class Credentials:
        def before_request(self, request, method, url, headers):
            calls.append((method, url))
            headers["authorization"] = "Bearer private-test-token"

    monkeypatch.setattr(pickup_mod, "_reader_credentials", lambda *_: Credentials())
    return calls


def _mock_http(monkeypatch, handler):
    import httpx

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs))


def test_private_fetch_authenticates_metadata_and_streams_audio(monkeypatch, tmp_path):
    import httpx

    auth_calls = _private_reader(monkeypatch, tmp_path)
    requests = []

    def handler(request):
        requests.append(request)
        assert request.headers["authorization"] == "Bearer private-test-token"
        return httpx.Response(200, content=b"private episode bytes")

    _mock_http(monkeypatch, handler)
    base = "https://storage.googleapis.com/sad-test/drafts/2026-12-14/"
    assert run(pickup_mod._http_fetch(base + "buzzsprout.json", None)) == b"private episode bytes"
    dest = tmp_path / "download" / "episode.mp3"
    assert run(pickup_mod._http_fetch(base + "episode.mp3", dest)) == b""
    assert dest.read_bytes() == b"private episode bytes"
    assert not dest.with_suffix(".mp3.part").exists()
    assert len(auth_calls) == len(requests) == 2


@pytest.mark.parametrize("url", [
    "https://cdn.example.com/sad-test/episode.mp3",
    "https://storage.googleapis.com/other-bucket/episode.mp3",
    "https://storage.googleapis.com.evil.example/sad-test/episode.mp3",
    "http://storage.googleapis.com/sad-test/episode.mp3",
])
def test_reader_token_is_never_sent_to_other_origins_or_buckets(monkeypatch, tmp_path, url):
    calls = _private_reader(monkeypatch, tmp_path)
    assert pickup_mod._gcs_headers(url) == {"Cache-Control": "no-cache"}
    assert calls == []


def test_private_fetch_does_not_follow_redirect_or_hide_permission_failure(monkeypatch, tmp_path):
    import httpx

    _private_reader(monkeypatch, tmp_path)
    requests = []
    status = [302]

    def handler(request):
        requests.append(request)
        return httpx.Response(status[0], headers={"location": "https://other.example/episode.mp3"})

    _mock_http(monkeypatch, handler)
    url = "https://storage.googleapis.com/sad-test/episode.mp3"
    with pytest.raises(pickup_mod.PickupError, match="Bucket returned 302"):
        run(pickup_mod._http_fetch(url, None))
    assert len(requests) == 1
    status[0] = 403
    with pytest.raises(pickup_mod.PickupError, match="Bucket returned 403"):
        run(pickup_mod._http_fetch(url, None))
    status[0] = 404
    assert run(pickup_mod._http_fetch(url, None)) is None


def test_private_auth_failure_is_reported_without_sensitive_exception_text(monkeypatch, tmp_path):
    _private_reader(monkeypatch, tmp_path)

    def fail(*_):
        raise ValueError("secret-private-key-must-not-appear")

    monkeypatch.setattr(pickup_mod, "_reader_credentials", fail)
    with pytest.raises(pickup_mod.PickupError) as exc:
        run(pickup_mod._http_fetch("https://storage.googleapis.com/sad-test/episode.mp3", None))
    assert str(exc.value) == "Private bucket authentication failed (ValueError)"


def test_keyless_impersonation_uses_reader_and_caches_short_lived_token(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT", "reader@test.iam.gserviceaccount.com")
    monkeypatch.setenv("PODCLICK_GCLOUD_PATH", "/test/gcloud")
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0, stdout="temporary-test-token\n", stderr="")

    monkeypatch.setattr(pickup_mod.subprocess, "run", fake_run)
    monkeypatch.setattr(pickup_mod.clock, "time", lambda: 2701)
    url = "https://storage.googleapis.com/sad-test/drafts/2026-12-14/episode.mp3"
    assert pickup_mod._gcs_headers(url)["authorization"] == "Bearer temporary-test-token"
    assert pickup_mod._gcs_headers(url)["authorization"] == "Bearer temporary-test-token"
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args == ["/test/gcloud", "auth", "print-access-token", "--impersonate-service-account=reader@test.iam.gserviceaccount.com", "--quiet"]
    assert kwargs == {"capture_output": True, "text": True, "timeout": 30}
    monkeypatch.setattr(pickup_mod.clock, "time", lambda: 5401)
    pickup_mod._gcs_headers(url)
    assert len(calls) == 2
    assert "authorization" not in pickup_mod._gcs_headers("https://cdn.example.com/file")
    assert len(calls) == 2


def test_impersonation_error_never_exposes_cli_output(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setenv("PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT", "reader@test.iam.gserviceaccount.com")
    monkeypatch.setattr(pickup_mod.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=1, stdout="secret-token", stderr="sensitive-provider-details"))
    with pytest.raises(pickup_mod.PickupError) as exc:
        pickup_mod._gcs_headers("https://storage.googleapis.com/sad-test/episode.mp3")
    assert str(exc.value) == "Private bucket impersonation failed; renew gcloud login and verify reader access"
