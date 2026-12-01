"""Idempotently seed the PodClick TEST show (slug podclick-test) and publish its feed.

Usage: venv/bin/python scripts/seed_test_show.py [--base-dir data/hosting]
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.hosting import store  # noqa: E402
from services.hosting.feed import validate_feed  # noqa: E402

SLUG = "podclick-test"
EPISODE_GUID = "podclick-test-episode-0001"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + list(args), check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", default=None)
    opts = parser.parse_args()
    base = opts.base_dir

    with tempfile.TemporaryDirectory() as work:
        show = store.get_show(SLUG, base_dir=base)
        if show is None:
            art = os.path.join(work, "artwork.jpg")
            ffmpeg("-f", "lavfi", "-i", "color=c=0x1e3a8a:s=1400x1400", "-frames:v", "1", art)
            show = store.create_show(
                SLUG, "PodClick Test Show",
                "Test feed for PodClick self-hosted publishing. Not a real show.",
                "PodClick", "test@example.com", artwork_path=art, is_test=True, base_dir=base,
            )
            print("Created show %s" % SLUG)
        else:
            print("Show %s already exists" % SLUG)

        if not any(e["guid"] == EPISODE_GUID for e in store.list_episodes(SLUG, base_dir=base)):
            audio = os.path.join(work, "tone.mp3")
            ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=20", "-ac", "1",
                   "-b:a", "64k", "-codec:a", "libmp3lame", audio)
            store.add_episode(SLUG, "Test Episode 1", "A 20 second test tone.", audio,
                              episode_number=1, guid=EPISODE_GUID, base_dir=base)
            print("Added episode %s" % EPISODE_GUID)
        else:
            print("Episode %s already exists" % EPISODE_GUID)

    result = store.publish_feed(SLUG, base_dir=base)
    feed_path = os.path.join(base or store.DEFAULT_BASE_DIR, "public", SLUG, "feed.xml")
    errors = validate_feed(open(feed_path, encoding="utf-8").read()) if result["storage"] == "local" else []
    print(json.dumps(result, indent=2))
    print("Feed URL: %s" % result["feed_url"])
    print("Validation: %s" % ("OK" if not errors else "; ".join(errors)))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
