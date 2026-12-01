"""RSS 2.0 podcast feed rendering (Apple/Spotify/Podcasting 2.0) and validation."""
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from typing import List, Optional
from xml.etree import ElementTree as ET

NS = {
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "atom": "http://www.w3.org/2005/Atom",
    "podcast": "https://podcastindex.org/namespace/1.0",
}
for _prefix, _uri in NS.items():
    ET.register_namespace(_prefix, _uri)

REQUIRED_CHANNEL = ["title", "link", "description", "language", "itunes:author", "itunes:image",
                    "itunes:category", "itunes:explicit", "itunes:owner"]


def _q(tag: str) -> str:
    if ":" in tag:
        prefix, local = tag.split(":", 1)
        return "{%s}%s" % (NS[prefix], local)
    return tag


def _sub(parent, tag: str, value=None, **attrs):
    element = ET.SubElement(parent, _q(tag), {(_q(k) if ":" in k else k): str(v) for k, v in attrs.items()})
    if value is not None:
        element.text = str(value)
    return element


def _parse_iso(value) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _yes_no(value) -> str:
    return "true" if value else "false"


def tracked_url(url: str, tracking_prefix: str = "") -> str:
    if not tracking_prefix:
        return url
    stripped = url
    for scheme in ("https://", "http://"):
        if stripped.startswith(scheme):
            stripped = stripped[len(scheme):]
            break
    return tracking_prefix + stripped


def render_feed(show: dict, episodes: List[dict], tracking_prefix: str = "") -> str:
    now = datetime.now(timezone.utc)
    rss = ET.Element("rss", {"version": "2.0"})
    channel = _sub(rss, "channel")
    link = show.get("link") or show.get("feed_url") or ""
    _sub(channel, "title", show.get("title", ""))
    _sub(channel, "link", link)
    _sub(channel, "description", show.get("description", ""))
    _sub(channel, "language", show.get("language") or "en")
    _sub(channel, "atom:link", href=show.get("feed_url", ""), rel="self", type="application/rss+xml")
    _sub(channel, "itunes:author", show.get("author", ""))
    owner = _sub(channel, "itunes:owner")
    _sub(owner, "itunes:name", show.get("author", ""))
    _sub(owner, "itunes:email", show.get("owner_email", ""))
    _sub(channel, "itunes:image", href=show.get("artwork_url") or "")
    _sub(channel, "itunes:category", text=show.get("category") or "Business")
    _sub(channel, "itunes:explicit", _yes_no(show.get("explicit")))
    _sub(channel, "itunes:type", "episodic")
    _sub(channel, "podcast:guid", show.get("podcast_guid", ""))
    _sub(channel, "podcast:locked", "yes" if show.get("locked", True) else "no", owner=show.get("owner_email", ""))

    dated = []
    for episode in episodes:
        published = _parse_iso(episode.get("pub_date"))
        if published is None or published > now:
            continue
        dated.append((published, episode))
    dated.sort(key=lambda pair: pair[0], reverse=True)

    for published, episode in dated:
        item = _sub(channel, "item")
        _sub(item, "title", episode.get("title", ""))
        _sub(item, "description", episode.get("description", ""))
        _sub(item, "content:encoded", episode.get("description", ""))
        _sub(item, "guid", episode.get("guid", ""), isPermaLink="false")
        _sub(item, "pubDate", format_datetime(published, usegmt=True))
        _sub(item, "enclosure", url=tracked_url(episode.get("audio_url", ""), tracking_prefix),
             length=int(episode.get("audio_bytes") or 0), type="audio/mpeg")
        if episode.get("duration_seconds") is not None:
            _sub(item, "itunes:duration", int(round(float(episode["duration_seconds"]))))
        if episode.get("episode_number") is not None:
            _sub(item, "itunes:episode", int(episode["episode_number"]))
        _sub(item, "itunes:explicit", _yes_no(episode.get("explicit", show.get("explicit"))))

    body = ET.tostring(rss, encoding="unicode")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body


def validate_feed(xml: str) -> List[str]:
    errors = []  # type: List[str]
    try:
        root = ET.fromstring(xml.encode("utf-8") if isinstance(xml, str) else xml)
    except ET.ParseError as exc:
        return ["Feed is not well-formed XML: %s" % exc]
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        return ["Feed has no <rss><channel> root."]
    for tag in REQUIRED_CHANNEL:
        element = channel.find(_q(tag))
        if element is None or (tag not in ("itunes:image", "itunes:owner", "itunes:category")
                                and not (element.text or "").strip()):
            errors.append("Channel is missing required <%s>." % tag)
    if not (channel.findtext(_q("itunes:owner") + "/" + _q("itunes:email")) or "").strip():
        errors.append("Channel owner email (<itunes:owner><itunes:email>) is missing.")
    image = channel.find(_q("itunes:image"))
    if image is None or not (image.get("href") or "").strip():
        errors.append("Channel artwork URL (<itunes:image href>) is missing.")
    category = channel.find(_q("itunes:category"))
    if category is not None and not (category.get("text") or "").strip():
        errors.append("Channel <itunes:category> has no text attribute.")
    items = channel.findall("item")
    if not items:
        errors.append("Feed has no episodes (<item>).")
    seen = set()
    for index, item in enumerate(items, 1):
        label = "Episode %d (%s)" % (index, item.findtext("title") or "untitled")
        guid = (item.findtext("guid") or "").strip()
        if not guid:
            errors.append("%s is missing a <guid>." % label)
        elif guid in seen:
            errors.append("%s has a duplicate guid %s." % (label, guid))
        else:
            seen.add(guid)
        pub = (item.findtext("pubDate") or "").strip()
        try:
            if not pub or parsedate_to_datetime(pub) is None:
                raise ValueError
        except (TypeError, ValueError):
            errors.append("%s has a missing or unparseable <pubDate>." % label)
        enclosure = item.find("enclosure")
        if enclosure is None:
            errors.append("%s is missing an <enclosure>." % label)
            continue
        if not (enclosure.get("url") or "").strip():
            errors.append("%s enclosure has no url." % label)
        try:
            if int(enclosure.get("length") or "") <= 0:
                raise ValueError
        except ValueError:
            errors.append("%s enclosure length must be an integer greater than 0." % label)
        if not (enclosure.get("type") or "").strip():
            errors.append("%s enclosure has no type." % label)
    return errors
