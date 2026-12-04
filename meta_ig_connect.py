"""
Connect PodClick to Instagram through your own Meta app, and check it.

  venv/bin/python meta_ig_connect.py              paste the token when asked (it isn't echoed)
  venv/bin/python meta_ig_connect.py --status     who's connected, token age, the post queue
  venv/bin/python meta_ig_connect.py --check-video URL
      creates an Instagram container for URL with the AI label on and waits until
      Instagram has fetched and processed it. It does NOT publish: this proves the
      AI flag is accepted and the video URL works. The unused container expires.

The token comes from the Meta App Dashboard (Instagram > API setup with Instagram
login > Generate access tokens). It's stored in data/meta_instagram.json (0600) and
refreshed automatically. Nothing here ever prints the token.
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from services import ig_queue, meta_instagram as meta  # noqa: E402


async def connect() -> int:
    token = getpass.getpass("Instagram access token (input hidden): ").strip()
    if not token:
        print("No token entered; nothing changed.")
        return 1
    client = meta.InstagramClient(token)
    try:
        who = await client.me()
    except meta.MetaError as exc:
        print(f"That token didn't work: {meta.scrub(exc, token)}")
        return 1
    if not who["user_id"]:
        print("Instagram accepted the token but returned no account id; nothing saved.")
        return 1
    now = datetime.now(timezone.utc).isoformat()
    meta.save_token({"access_token": token, "user_id": who["user_id"], "username": who["username"],
                     "account_type": who["account_type"], "saved_at": now, "refreshed_at": None,
                     "expires_at": None, "source": "connect"})
    print(f"Connected @{who['username']} ({who['account_type'] or 'account type not reported'}).")
    print("Story Desk will now send Instagram posts through your Meta app, with the AI label on reels.")
    print("Restart PodClick so the 10:01 publisher picks it up.")
    return 0


async def status() -> int:
    rec = meta.load_token()
    if not rec:
        print("Not connected. Run: venv/bin/python meta_ig_connect.py")
        return 1
    print(f"Connected: @{rec.get('username') or '?'}  (saved {rec.get('saved_at')}, "
          f"refreshed {rec.get('refreshed_at') or 'never'}, expires {rec.get('expires_at') or 'unknown'})")
    q = ig_queue.items()
    if not q:
        print("Queue: empty")
    for it in sorted(q, key=lambda x: x["publish_at"]):
        first = (it.get("caption") or "").strip().splitlines()[:1]
        print(f"  {it['publish_at'][:16]}  {it['status']:<12} {'AI label' if it['ai_generated'] else '        '}  "
              f"{(first[0][:50] if first else '')}" + (f"  — {it['error'][:80]}" if it.get("error") else ""))
    return 0


async def check_video(url: str) -> int:
    try:
        client = meta.InstagramClient.from_store(poll_interval=10)
        cid = await client.create_reel(url, "PodClick connection check (not published)", ai_generated=True)
        print(f"Container {cid} created with is_ai_generated=true. Waiting for Instagram to process it...")
        await client.wait_ready(cid)
    except meta.MetaError as exc:
        print(f"Check failed: {exc}")
        return 1
    print("FINISHED — Instagram accepted the AI flag and fetched the video. Nothing was published.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--check-video", metavar="URL")
    a = ap.parse_args()
    if a.status:
        return asyncio.run(status())
    if a.check_video:
        return asyncio.run(check_video(a.check_video))
    return asyncio.run(connect())


if __name__ == "__main__":
    sys.exit(main())
