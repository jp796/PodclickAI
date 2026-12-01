"""Tests for services/hosting/analytics.py. No real network calls."""
from datetime import date, timedelta
from typing import List, Optional

import pytest

import config
from services.hosting import analytics as a


class FakeResp:
    def __init__(self, status: int, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class FakeClient:
    def __init__(self, status: int = 200, payload=None):
        self.status = status
        self.payload = payload if payload is not None else []
        self.calls: List[dict] = []

    async def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "params": params, "timeout": timeout})
        return FakeResp(self.status, self.payload)

    async def post(self, *args, **kwargs):  # pragma: no cover - must never be used
        raise AssertionError("Buzzsprout must only be called with GET")


# -- fetch -------------------------------------------------------------------

async def test_fetch_success_normalizes():
    client = FakeClient(200, [{
        "id": 7, "title": "Ep 7", "episode_number": 7, "published_at": "2026-11-01T10:00:00-05:00",
        "duration": 1800, "total_plays": 123, "audio_url": "https://x/7.mp3", "extra": "ignored",
    }])
    eps = await a.fetch_buzzsprout_episodes("KEY", "999", client=client)
    assert client.calls[0]["url"] == "https://www.buzzsprout.com/api/999/episodes.json"
    assert client.calls[0]["headers"]["Authorization"] == "Token token=KEY"
    assert client.calls[0]["timeout"] == 30.0
    assert eps == [{
        "id": 7, "title": "Ep 7", "episode_number": 7, "published_at": "2026-11-01T10:00:00-05:00",
        "duration_seconds": 1800, "total_plays": 123, "audio_url": "https://x/7.mp3",
    }]


async def test_fetch_401_raises():
    with pytest.raises(RuntimeError, match="401"):
        await a.fetch_buzzsprout_episodes("KEY", "999", client=FakeClient(401, {"error": "no"}))


async def test_fetch_missing_total_plays_is_zero():
    eps = await a.fetch_buzzsprout_episodes("K", "1", client=FakeClient(200, [{"id": 1, "title": "x"}]))
    assert eps[0]["total_plays"] == 0
    assert eps[0]["published_at"] is None


async def test_fetch_total_downloads_fallback():
    eps = await a.fetch_buzzsprout_episodes(
        "K", "1", client=FakeClient(200, [{"id": 1, "total_downloads": 77}]))
    assert eps[0]["total_plays"] == 77
    assert "total_downloads" not in eps[0]


# -- snapshots ---------------------------------------------------------------

def test_snapshot_write_overwrite_load(tmp_path):
    base = str(tmp_path)
    r1 = a.record_snapshot([{"id": 1, "total_plays": 5}], day="2026-11-01", base_dir=base)
    assert r1["episode_count"] == 1 and r1["total_plays"] == 5
    assert r1["path"].endswith("analytics/snapshots/buzzsprout/2026-11-01.json")
    r2 = a.record_snapshot([{"id": 1, "total_plays": 9}, {"id": 2, "total_plays": 1}],
                           day="2026-11-01", base_dir=base)
    assert r2["total_plays"] == 10
    a.record_snapshot([{"id": 1, "total_plays": 3}], day="2026-10-30", base_dir=base)
    folder = tmp_path / "analytics" / "snapshots" / "buzzsprout"
    (folder / "2026-10-31.json").write_text("{not json")
    assert not [p for p in folder.iterdir() if p.name.endswith(".tmp")]

    snaps = a.load_snapshots(base_dir=base)
    assert [s["day"] for s in snaps] == ["2026-10-30", "2026-11-01"]
    assert len(snaps[1]["episodes"]) == 2


def test_load_snapshots_missing_dir(tmp_path):
    assert a.load_snapshots(base_dir=str(tmp_path / "nope")) == []


# -- compute_metrics ---------------------------------------------------------

def test_metrics_empty():
    m = a.compute_metrics([])
    assert m["as_of"] is None and m["snapshot_days"] == 0
    assert m["totals"] == {"episodes": 0, "total_plays": 0, "plays_7d": None, "plays_30d": None}
    assert m["episodes"] == [] and m["trend"] == []
    assert m["sponsor_value"]["per_month"] == 0.0
    assert m["per_episode"]["best"] is None
    assert m["milestones"]["publishing_cadence_days"] is None


def test_metrics_single_snapshot():
    m = a.compute_metrics([{"day": "2026-11-01", "episodes": [
        {"id": 1, "title": "A", "published_at": "2026-10-25", "total_plays": 40}]}])
    assert m["totals"]["plays_7d"] is None and m["totals"]["plays_30d"] is None
    assert m["episodes"][0]["plays_7d"] is None
    assert m["trend"] == [{"day": "2026-11-01", "total_plays": 40, "delta": None}]
    assert "using median of all" in m["sponsor_value"]["basis_note"]


def _series(days: int = 40, end: Optional[date] = None) -> List[dict]:
    """Episode A (old, +10/day), B (old, +2/day), C (recent, +5/day)."""
    end = end or date(2026, 12, 1)
    snaps = []
    for i in range(days):
        d = end - timedelta(days=days - 1 - i)
        snaps.append({"day": d.isoformat(), "episodes": [
            {"id": "a", "title": "A", "published_at": "2026-09-01", "total_plays": 1000 + 10 * i},
            {"id": "b", "title": "B", "published_at": "2026-09-15", "total_plays": 200 + 2 * i},
            {"id": "c", "title": "C", "published_at": "2026-11-20", "total_plays": 5 * i},
        ]})
    return snaps


def test_metrics_40_day_series():
    m = a.compute_metrics(_series(), today="2026-12-01")
    # latest i=39: a=1390, b=278, c=195 -> 1863
    assert m["as_of"] == "2026-12-01" and m["snapshot_days"] == 40
    assert m["totals"]["total_plays"] == 1863
    assert m["totals"]["plays_7d"] == 7 * 17
    assert m["totals"]["plays_30d"] == 30 * 17
    ep = {e["id"]: e for e in m["episodes"]}
    assert ep["a"]["plays_7d"] == 70 and ep["a"]["plays_30d"] == 300
    assert [e["id"] for e in m["episodes"]] == ["c", "b", "a"]
    assert ep["c"]["age_days"] == 11
    assert m["per_episode"]["median"] == 278.0
    assert m["per_episode"]["best"] == {"title": "A", "total_plays": 1390}
    assert m["trend"][-1]["delta"] == 17 and m["trend"][0]["delta"] is None

    sv = m["sponsor_value"]
    # mature episodes a,b -> median (1390+278)/2 = 834
    assert sv["basis_downloads"] == 834.0
    assert "30 days old" in sv["basis_note"]
    assert sv["per_episode"] == {"preroll": 15.01, "midroll": 20.85, "postroll": 8.34}
    # one episode (c) published in last 30 days
    assert sv["per_month"] == round(15.01 + 20.85, 2)

    ms = m["milestones"]
    assert ms["episodes_published"] == 3 and ms["next_episode_milestone"] == 10
    # gaps: 09-01->09-15 = 14, 09-15->11-20 = 66 -> median 40
    assert ms["publishing_cadence_days"] == 40.0


def test_metrics_custom_cpm():
    m = a.compute_metrics(_series(), cpm={"midroll": 30}, today="2026-12-01")
    assert m["sponsor_value"]["per_episode"]["midroll"] == 25.02


# -- run_daily_snapshot ------------------------------------------------------

async def test_run_daily_not_configured(monkeypatch, tmp_path):
    monkeypatch.setattr(config.settings, "buzzsprout_api_key", "", raising=False)
    monkeypatch.setattr(config.settings, "buzzsprout_podcast_id", "123", raising=False)
    r = await a.run_daily_snapshot(base_dir=str(tmp_path), client=FakeClient())
    assert r == {"ok": False, "reason": "buzzsprout_not_configured"}


async def test_run_daily_success_and_error(monkeypatch, tmp_path):
    monkeypatch.setattr(config.settings, "buzzsprout_api_key", "SECRETKEY", raising=False)
    monkeypatch.setattr(config.settings, "buzzsprout_podcast_id", "123", raising=False)
    ok = await a.run_daily_snapshot(base_dir=str(tmp_path),
                                    client=FakeClient(200, [{"id": 1, "total_plays": 4}]))
    assert ok["ok"] is True and ok["total_plays"] == 4 and ok["source"] == "buzzsprout"
    bad = await a.run_daily_snapshot(base_dir=str(tmp_path), client=FakeClient(500, {}))
    assert bad["ok"] is False and "SECRETKEY" not in bad["reason"]


# -- OP3 ---------------------------------------------------------------------

async def test_op3_success_and_failure():
    c = FakeClient(200, {"rows": []})
    assert await a.fetch_op3_downloads("uuid-1", "tok", client=c) == {"rows": []}
    assert c.calls[0]["params"] == {"showUuid": "uuid-1"}
    assert c.calls[0]["headers"]["Authorization"] == "Bearer tok"
    r = await a.fetch_op3_downloads("uuid-1", "tok", client=FakeClient(403, {}))
    assert r["ok"] is False
