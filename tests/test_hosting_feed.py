from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

from services.hosting.feed import NS, render_feed, validate_feed

SHOW = {
    "slug": "t", "title": "Tom & Jerry <Show>", "description": "desc", "author": "JP",
    "owner_email": "owner@example.com", "language": "en", "category": "Business", "explicit": False,
    "artwork_url": "https://media.example.com/t/artwork.jpg", "podcast_guid": "abc",
    "feed_url": "https://media.example.com/t/feed.xml",
}


def ep(guid, days_ago, **kw):
    base = {
        "guid": guid, "title": "Ep " + guid, "description": "d",
        "pub_date": (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(),
        "audio_url": "https://media.example.com/t/episodes/%s.mp3" % guid, "audio_bytes": 1234,
        "duration_seconds": 20, "episode_number": 1,
    }
    base.update(kw)
    return base


def parse(xml):
    return ET.fromstring(xml.encode("utf-8")).find("channel")


def test_render_parses_and_has_required_tags():
    xml = render_feed(SHOW, [ep("a", 2), ep("b", 1)])
    ch = parse(xml)
    assert ch.find("{%s}owner/{%s}email" % (NS["itunes"], NS["itunes"])).text == "owner@example.com"
    assert ch.find("{%s}link" % NS["atom"]).get("rel") == "self"
    assert ch.find("{%s}guid" % NS["podcast"]).text == "abc"
    items = ch.findall("item")
    assert [i.findtext("guid") for i in items] == ["b", "a"]
    enc = items[0].find("enclosure")
    assert enc.get("length") == "1234" and enc.get("type") == "audio/mpeg"
    assert items[0].find("guid").get("isPermaLink") == "false"
    assert items[0].findtext("{%s}duration" % NS["itunes"]) == "20"
    assert validate_feed(xml) == []


def test_escaping():
    xml = render_feed(SHOW, [ep("a", 1, title="A & B <c>")])
    assert "A &amp; B &lt;c&gt;" in xml
    ch = parse(xml)
    assert ch.findtext("title") == "Tom & Jerry <Show>"
    assert ch.find("item").findtext("title") == "A & B <c>"


def test_future_episode_omitted():
    ch = parse(render_feed(SHOW, [ep("past", 1), ep("future", -3)]))
    assert [i.findtext("guid") for i in ch.findall("item")] == ["past"]


def test_tracking_prefix():
    ch = parse(render_feed(SHOW, [ep("a", 1)], tracking_prefix="https://op3.dev/e/"))
    assert ch.find("item/enclosure").get("url") == "https://op3.dev/e/media.example.com/t/episodes/a.mp3"


def has(errors, text):
    return any(text in e for e in errors)


def test_validate_unparseable():
    assert has(validate_feed("<rss><channel>"), "well-formed")


def test_validate_missing_channel_fields():
    show = dict(SHOW, owner_email="", artwork_url="", title="")
    errors = validate_feed(render_feed(show, [ep("a", 1)]))
    assert has(errors, "<title>")
    assert has(errors, "owner email")
    assert has(errors, "artwork")


def test_validate_no_items():
    assert has(validate_feed(render_feed(SHOW, [])), "no episodes")


def test_validate_item_errors():
    xml = render_feed(SHOW, [ep("a", 1, audio_bytes=0), ep("a", 2, audio_url="")])
    errors = validate_feed(xml)
    assert has(errors, "length")
    assert has(errors, "duplicate guid")
    assert has(errors, "no url")


def test_validate_missing_guid_pubdate_enclosure_type():
    xml = render_feed(SHOW, [ep("a", 1)])
    xml = xml.replace("<guid isPermaLink=\"false\">a</guid>", "")
    xml = xml.replace('type="audio/mpeg"', "")
    import re
    xml = re.sub(r"<pubDate>[^<]*</pubDate>", "<pubDate>not a date</pubDate>", xml)
    errors = validate_feed(xml)
    assert has(errors, "missing a <guid>")
    assert has(errors, "pubDate")
    assert has(errors, "no type")
    xml2 = re.sub(r"<enclosure[^>]*/>", "", render_feed(SHOW, [ep("a", 1)]))
    assert has(validate_feed(xml2), "missing an <enclosure>")
