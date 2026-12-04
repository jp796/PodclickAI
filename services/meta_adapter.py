"""
MetaInstagramAdapter — the SocialService implementation for Instagram through
JP's own Meta app (contract 5: every social publish goes through SocialService).

Instagram only, Reels only (that's what Story Desk posts). `schedule` queues the
post in services/ig_queue.py, which publishes it on the day; `publish` posts now.
`platform_specific["ai_generated"]` sets Instagram's AI label.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from services import ig_queue, meta_instagram as meta
from services.social_service import SocialAuthError, SocialPublishError, SocialService


def _one_video(media_urls: Optional[List[str]]) -> str:
    urls = [u for u in (media_urls or []) if u]
    if len(urls) != 1:
        raise SocialPublishError("Instagram via the Meta app posts one reel: pass exactly one video URL.", 400)
    return urls[0]


def _check_platform(platform: str) -> None:
    if platform != "instagram":
        raise SocialPublishError(f"MetaInstagramAdapter only posts to Instagram, not {platform}.", 400)


class MetaInstagramAdapter(SocialService):
    def __init__(self, client: Optional[meta.InstagramClient] = None):
        self._client = client

    def _get_client(self) -> meta.InstagramClient:
        if self._client is None:
            try:
                self._client = meta.InstagramClient.from_store()
            except meta.MetaError as exc:
                raise SocialAuthError(str(exc))
        return self._client

    async def publish(self, location_id: str, platform: str, caption: str, account_id: str,
                      media_urls: Optional[List[str]] = None, first_comment: Optional[str] = None,
                      platform_specific: Optional[Dict[str, Any]] = None) -> str:
        _check_platform(platform)
        ps = platform_specific or {}
        client = self._get_client()
        try:
            cid = await client.create_reel(_one_video(media_urls), caption, bool(ps.get("ai_generated")))
            await client.wait_ready(cid)
            return await client.publish(cid)
        except meta.MetaError as exc:
            raise SocialPublishError(str(exc))

    async def schedule(self, location_id: str, platform: str, caption: str, account_id: str,
                       scheduled_at: str, media_urls: Optional[List[str]] = None,
                       first_comment: Optional[str] = None,
                       platform_specific: Optional[Dict[str, Any]] = None) -> str:
        """Queue the reel for `scheduled_at`. Idempotent on platform_specific['dedupe_key']."""
        _check_platform(platform)
        ps = platform_specific or {}
        key = str(ps.get("dedupe_key") or "")
        if not key:
            raise SocialPublishError("schedule needs platform_specific['dedupe_key'] so a re-approve "
                                     "can't queue the same post twice.", 400)
        item = ig_queue.enqueue(key=key, caption=caption, video_url=_one_video(media_urls),
                                ai_generated=bool(ps.get("ai_generated")),
                                publish_at=ig_queue._parse(scheduled_at),
                                job_id=str(ps.get("job_id") or ""), story=ps.get("story"))
        return item["id"]

    async def get_status(self, location_id: str, provider_post_id: str) -> Dict[str, Any]:
        for it in ig_queue.items():
            if it["id"] == provider_post_id:
                status = {"queued": "scheduled", "publishing": "scheduled", "published": "published",
                          "failed": "failed", "stale": "failed"}.get(it["status"], "unknown")
                return {"status": status, "error": it.get("error") or None, "queue_status": it["status"],
                        "media_id": it.get("media_id") or None, "publish_at": it["publish_at"],
                        "ai_generated": it.get("ai_generated")}
        return {"status": "unknown", "error": "not in the Instagram queue"}

    async def fetch_analytics(self, location_id: str, provider_post_id: str) -> Dict[str, Any]:
        return {}

    async def list_accounts(self, location_id: str) -> List[Dict[str, Any]]:
        rec = meta.load_token()
        if not rec:
            return []
        return [{"id": str(rec.get("user_id") or ""), "name": str(rec.get("username") or ""),
                 "platform": "instagram", "expired": False}]


meta_adapter = MetaInstagramAdapter()
