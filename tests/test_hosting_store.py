import os
import types
from xml.etree import ElementTree as ET

import pytest

from services.hosting import storage, store
from services.hosting.feed import validate_feed


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    # Force local storage and no OP3 prefix regardless of the real environment.
    monkeypatch.setattr(storage, "_setting", lambda name: "")
    monkeypatch.setattr(store, "settings", types.SimpleNamespace(op3_prefix_enabled=False))


def make_file(tmp_path, name, size):
    path = tmp_path / name
    path.write_bytes(b"\xff" * size)
    return str(path)


def new_show(base, tmp_path, slug="demo-show"):
    art = make_file(tmp_path, "art.jpg", 10)
    return store.create_show(slug, "Demo & Co", "A show", "JP", "jp@example.com",
                             artwork_path=art, base_dir=base)


def test_round_trip(tmp_path):
    base = str(tmp_path / "hosting")
    show = new_show(base, tmp_path)
    assert show["artwork_url"].endswith("/demo-show/artwork.jpg")
    assert show["is_test"] is True and show["podcast_guid"]
    assert store.get_show("demo-show", base_dir=base) == show
    assert [s["slug"] for s in store.list_shows(base_dir=base)] == ["demo-show"]
    assert store.get_show("nope", base_dir=base) is None
    audio = make_file(tmp_path, "a.mp3", 4321)
    episode = store.add_episode("demo-show", "Ep 1", "d", audio, episode_number=1,
                                duration_seconds=20, base_dir=base)
    assert episode["audio_bytes"] == os.path.getsize(audio) == 4321
    stored = os.path.join(base, "public", "demo-show", "episodes", episode["guid"] + ".mp3")
    assert os.path.getsize(stored) == 4321
    assert store.list_episodes("demo-show", base_dir=base) == [episode]
    assert set(episode) >= {"guid", "title", "description", "episode_number", "pub_date",
                            "audio_url", "audio_bytes", "duration_seconds", "created_at"}


def test_duplicate_and_invalid_slug(tmp_path):
    base = str(tmp_path / "hosting")
    new_show(base, tmp_path)
    with pytest.raises(ValueError):
        new_show(base, tmp_path)
    for bad in ("A", "x", "has space", "../etc"):
        with pytest.raises(ValueError):
            store.create_show(bad, "t", "d", "a", "e@x.com", base_dir=base)


def test_guid_stability(tmp_path):
    base = str(tmp_path / "hosting")
    show = new_show(base, tmp_path)
    audio = make_file(tmp_path, "a.mp3", 100)
    ep = store.add_episode("demo-show", "Ep", "d", audio, guid="fixed-guid", duration_seconds=5, base_dir=base)
    store.add_episode("demo-show", "Ep2", "d", audio, duration_seconds=5, base_dir=base)
    store.publish_feed("demo-show", base_dir=base)
    assert ep["guid"] == "fixed-guid"
    assert store.list_episodes("demo-show", base_dir=base)[0]["guid"] == "fixed-guid"
    assert store.get_show("demo-show", base_dir=base)["podcast_guid"] == show["podcast_guid"]
    with pytest.raises(ValueError):
        store.add_episode("demo-show", "dupe", "d", audio, guid="fixed-guid", base_dir=base)


def test_ffprobe_missing_tolerated(tmp_path, monkeypatch):
    base = str(tmp_path / "hosting")
    new_show(base, tmp_path)

    def boom(*a, **k):
        raise FileNotFoundError("ffprobe")

    monkeypatch.setattr(store.subprocess, "run", boom)
    ep = store.add_episode("demo-show", "Ep", "d", make_file(tmp_path, "a.mp3", 50), base_dir=base)
    assert ep["duration_seconds"] is None


def test_key_traversal_rejected(tmp_path):
    local = storage.LocalStorage(base_dir=str(tmp_path))
    for key in ("../x", "/abs", "a/../../b"):
        with pytest.raises(ValueError):
            local.put_bytes(key, b"x", "text/plain")
        with pytest.raises(ValueError):
            local.public_url(key)
    local.put_bytes("ok/file.txt", b"hi", "text/plain")
    assert local.exists("ok/file.txt")
    assert local.public_url("ok/file.txt") == "http://127.0.0.1:8765/hosting/public/ok/file.txt"


def test_get_storage_selects_r2_only_when_fully_configured(monkeypatch):
    full = {"r2_account_id": "acct", "r2_access_key_id": "k", "r2_secret_access_key": "s",
            "r2_bucket": "b", "hosting_public_base_url": "https://media.example.com"}
    monkeypatch.setattr(storage, "_setting", lambda n: full.get(n, ""))
    r2 = storage.get_storage()
    assert r2.name == "r2" and r2.endpoint_url == "https://acct.r2.cloudflarestorage.com"
    assert r2.public_url("x/feed.xml") == "https://media.example.com/x/feed.xml"
    partial = dict(full, r2_bucket="")
    monkeypatch.setattr(storage, "_setting", lambda n: partial.get(n, ""))
    assert storage.get_storage().name == "local"


def test_publish_feed_valid(tmp_path, monkeypatch):
    base = str(tmp_path / "hosting")
    new_show(base, tmp_path)
    with pytest.raises(ValueError):
        store.publish_feed("demo-show", base_dir=base)  # no episodes yet
    store.add_episode("demo-show", "Ep <1>", "d", make_file(tmp_path, "a.mp3", 999),
                      episode_number=1, duration_seconds=20, base_dir=base)
    result = store.publish_feed("demo-show", base_dir=base)
    assert result["episode_count"] == 1 and result["storage"] == "local"
    path = os.path.join(base, "public", "demo-show", "feed.xml")
    xml = open(path, encoding="utf-8").read()
    assert result["bytes"] == os.path.getsize(path)
    assert validate_feed(xml) == []
    monkeypatch.setattr(store, "settings", types.SimpleNamespace(op3_prefix_enabled=True))
    store.publish_feed("demo-show", base_dir=base)
    url = ET.parse(path).getroot().find("channel/item/enclosure").get("url")
    assert url.startswith("https://op3.dev/e/127.0.0.1:8765/")
