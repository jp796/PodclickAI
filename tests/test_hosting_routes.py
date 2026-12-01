"""
Self-hosted feed + analytics HTTP surface — routers/hosting.py on a THROWAWAY app.

The services.hosting.{store, feed, storage, analytics} modules are replaced with
in-memory fakes installed into sys.modules, so these tests never depend on the
real implementations and never touch the network or Buzzsprout.
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from routers import hosting as hosting_mod


class _Storage:
    name = "local"

    def public_url(self, key):
        return "http://t/hosting/public/" + key


@pytest.fixture
def fakes(monkeypatch, tmp_path):
    shows = {}
    episodes = {}
    calls = {}

    store = types.ModuleType("services.hosting.store")

    def create_show(slug, title, description, author, owner_email, language="en",
                    category="Business", explicit=False, artwork_path=None,
                    is_test=True, base_dir=None):
        if slug in shows:
            raise ValueError("slug already taken")
        shows[slug] = {"slug": slug, "title": title, "is_test": is_test,
                       "feed_url": "http://t/hosting/public/%s/feed.xml" % slug}
        episodes[slug] = []
        return shows[slug]

    def add_episode(slug, title, description, audio_path, pub_date=None,
                    episode_number=None, guid=None, duration_seconds=None):
        ep = {"title": title, "audio_path": audio_path}
        episodes[slug].append(ep)
        return ep

    store.create_show = create_show
    store.get_show = lambda slug: shows.get(slug)
    store.list_shows = lambda: list(shows.values())
    store.add_episode = add_episode
    store.list_episodes = lambda slug: episodes.get(slug, [])
    store.publish_feed = lambda slug: {"feed_url": shows[slug]["feed_url"], "episode_count": 0,
                                       "bytes": 10, "storage": "local", "published_at": "x"}

    feed = types.ModuleType("services.hosting.feed")
    feed.validate_feed = lambda xml: [] if "<rss" in xml else ["not rss"]

    storage = types.ModuleType("services.hosting.storage")
    storage.get_storage = lambda: _Storage()

    analytics = types.ModuleType("services.hosting.analytics")
    analytics.load_snapshots = lambda source="buzzsprout": [{"day": "2026-11-30"}]

    def compute_metrics(snapshots, cpm=None):
        calls["cpm"] = cpm
        return {"as_of": "2026-11-30", "snapshot_days": len(snapshots),
                "totals": {"episodes": 3, "total_plays": 120, "plays_7d": None, "plays_30d": None},
                "per_episode": {"mean": 40, "median": 38, "p75": 50,
                                "best": {"title": "Ep 1", "total_plays": 60}},
                "episodes": [], "trend": [{"day": "2026-11-30", "total_plays": 120, "delta": None}],
                "sponsor_value": {}, "milestones": {}}

    async def run_daily_snapshot():
        return {"ok": True, "fake": True}

    analytics.compute_metrics = compute_metrics
    analytics.run_daily_snapshot = run_daily_snapshot

    pkg = types.ModuleType("services.hosting")
    pkg.store, pkg.feed, pkg.storage, pkg.analytics = store, feed, storage, analytics
    monkeypatch.setitem(sys.modules, "services.hosting", pkg)
    for name, mod in (("store", store), ("feed", feed), ("storage", storage), ("analytics", analytics)):
        monkeypatch.setitem(sys.modules, "services.hosting." + name, mod)

    fake_config = types.ModuleType("config")
    fake_config.settings = types.SimpleNamespace(
        buzzsprout_api_key="", buzzsprout_podcast_id="",
        sponsor_cpm_preroll=18.0, sponsor_cpm_midroll=25.0, sponsor_cpm_postroll=10.0)
    monkeypatch.setitem(sys.modules, "config", fake_config)

    public = tmp_path / "public"
    public.mkdir()
    monkeypatch.setattr(hosting_mod, "PUBLIC_DIR", public)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(hosting_mod, "DATA_DIR", data)
    monkeypatch.setattr(hosting_mod, "ROOT", tmp_path)
    return types.SimpleNamespace(public=public, data=data, calls=calls, tmp=tmp_path)


@pytest.fixture
async def client():
    app = FastAPI()
    app.include_router(hosting_mod.router)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        yield c


SHOW = {"slug": "test-show", "title": "Test Show", "description": "d",
        "author": "a", "owner_email": "a@example.com"}


async def test_page_serves_with_nav(client):
    r = await client.get("/analytics")
    assert r.status_code == 200
    assert "/static/podclick-nav.js" in r.text
    assert "podclick-design.css" in r.text


async def test_summary_shape(fakes, client):
    r = await client.get("/api/analytics/summary")
    assert r.status_code == 200
    body = r.json()
    assert body["totals"]["total_plays"] == 120
    assert isinstance(body["configured"], bool)
    assert body["hosting"]["storage"] == "local"
    assert body["hosting"]["shows"] == []
    assert fakes.calls["cpm"] == {"preroll": 18.0, "midroll": 25.0, "postroll": 10.0}
    assert body["configured"] is False


async def test_snapshot_returns_fake(fakes, client):
    r = await client.post("/api/analytics/snapshot")
    assert r.json() == {"ok": True, "fake": True}


async def test_show_create_duplicate_missing(fakes, client):
    assert (await client.post("/api/hosting/shows", json=SHOW)).status_code == 200
    assert (await client.post("/api/hosting/shows", json=SHOW)).status_code == 400
    assert (await client.get("/api/hosting/shows/nope")).status_code == 404
    r = await client.get("/api/hosting/shows/test-show")
    assert r.status_code == 200 and r.json()["show"]["slug"] == "test-show"
    assert len((await client.get("/api/hosting/shows")).json()["shows"]) == 1


async def test_episode_audio_must_live_in_data(fakes, client):
    await client.post("/api/hosting/shows", json=SHOW)
    bad = {"title": "Ep", "description": "", "audio_path": "/etc/passwd"}
    assert (await client.post("/api/hosting/shows/test-show/episodes", json=bad)).status_code == 400
    sneaky = dict(bad, audio_path="data/../secrets.mp3")
    assert (await client.post("/api/hosting/shows/test-show/episodes", json=sneaky)).status_code == 400
    (fakes.data / "ep1.mp3").write_bytes(b"x")
    ok = dict(bad, audio_path="data/ep1.mp3")
    r = await client.post("/api/hosting/shows/test-show/episodes", json=ok)
    assert r.status_code == 200
    assert Path(r.json()["audio_path"]) == (fakes.data / "ep1.mp3").resolve()


async def test_validate_reads_local_feed(fakes, client):
    await client.post("/api/hosting/shows", json=SHOW)
    r = await client.get("/api/hosting/shows/test-show/validate")
    assert r.json()["valid"] is False
    (fakes.public / "test-show").mkdir()
    (fakes.public / "test-show" / "feed.xml").write_text("<rss></rss>")
    r = await client.get("/api/hosting/shows/test-show/validate")
    assert r.json() == {"valid": True, "errors": [],
                        "feed_url": "http://t/hosting/public/test-show/feed.xml"}


async def test_public_files_types_range_traversal(fakes, client):
    show = fakes.public / "test-show"
    show.mkdir()
    (show / "feed.xml").write_text("<rss/>")
    (show / "ep.mp3").write_bytes(bytes(range(256)) * 4)
    (fakes.tmp / "secret.txt").write_text("nope")

    r = await client.get("/hosting/public/test-show/feed.xml")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/rss+xml; charset=utf-8"

    r = await client.get("/hosting/public/test-show/ep.mp3")
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
    assert len(r.content) == 1024

    r = await client.get("/hosting/public/test-show/ep.mp3", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206
    assert len(r.content) == 100
    assert r.content == bytes(range(100))
    assert r.headers["content-range"] == "bytes 0-99/1024"

    r = await client.head("/hosting/public/test-show/ep.mp3")
    assert r.status_code == 200

    r = await client.get("/hosting/public/test-show/ep.mp3", headers={"Range": "bytes=5000-"})
    assert r.status_code == 416

    r = await client.get("/hosting/public/../secret.txt")
    assert r.status_code == 404
    r = await client.get("/hosting/public/%2e%2e/secret.txt")
    assert r.status_code == 404
    r = await client.get("/hosting/public/test-show/missing.mp3")
    assert r.status_code == 404
