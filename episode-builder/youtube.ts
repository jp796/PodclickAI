/**
 * YouTube upload (YouTube Data API v3, resumable upload).
 *
 * Credentials: an OAuth client (YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET)
 * and a refresh token for the channel, made once with
 *   bun run youtube-auth.ts
 * Quota: an upload costs ~1,600 of the default 10,000 daily units.
 */
import { readFileSync, statSync } from "node:fs";
import { config } from "./config";

export function youtubeConfigured(): boolean {
  const y = config.youtube;
  return Boolean(y.clientId && y.clientSecret && y.refreshToken);
}

async function accessToken(): Promise<string> {
  const res = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: config.youtube.clientId,
      client_secret: config.youtube.clientSecret,
      refresh_token: config.youtube.refreshToken,
      grant_type: "refresh_token",
    }),
  });
  const body = (await res.json()) as { access_token?: string; error?: string; error_description?: string };
  if (!res.ok || !body.access_token) throw new Error(`YouTube token refresh failed: ${body.error ?? res.status} ${body.error_description ?? ""}`);
  return body.access_token;
}

/** YouTube rejects < and > in titles/descriptions and caps their length. */
function clean(s: string, max: number): string {
  return s.replace(/[<>]/g, "").slice(0, max);
}

export async function uploadToYouTube(o: {
  videoFile: string;
  thumbnail: string | null;
  title: string;
  description: string;
  tags: string[];
}): Promise<{ videoId: string; url: string }> {
  const token = await accessToken();
  const size = statSync(o.videoFile).size;
  const init = await fetch("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json; charset=UTF-8",
      "X-Upload-Content-Type": "video/mp4",
      "X-Upload-Content-Length": String(size),
    },
    body: JSON.stringify({
      snippet: {
        title: clean(o.title, 100),
        description: clean(o.description, 5000),
        tags: o.tags.slice(0, 20),
        categoryId: config.youtube.categoryId,
        defaultLanguage: "en",
        defaultAudioLanguage: "en",
      },
      status: {
        privacyStatus: config.youtube.privacy,
        selfDeclaredMadeForKids: false,
        // AI voice + avatar: YouTube's altered/synthetic content disclosure.
        containsSyntheticMedia: true,
      },
    }),
  });
  const uploadUrl = init.headers.get("location");
  if (!init.ok || !uploadUrl) throw new Error(`YouTube upload init failed: ${init.status} ${(await init.text()).slice(0, 500)}`);

  const put = await fetch(uploadUrl, { method: "PUT", headers: { "Content-Type": "video/mp4", "Content-Length": String(size) }, body: readFileSync(o.videoFile) });
  const video = (await put.json()) as { id?: string; error?: unknown };
  if (!put.ok || !video.id) throw new Error(`YouTube upload failed: ${put.status} ${JSON.stringify(video).slice(0, 500)}`);

  if (o.thumbnail) {
    const thumb = await fetch(`https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=${video.id}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "image/jpeg" },
      body: readFileSync(o.thumbnail),
    });
    // Custom thumbnails need a verified channel; a failure here shouldn't fail the upload.
    if (!thumb.ok) console.warn(`  thumbnail not set (${thumb.status}): verify the channel to allow custom thumbnails`);
  }

  if (config.youtube.playlistId) {
    const pl = await fetch("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ snippet: { playlistId: config.youtube.playlistId, resourceId: { kind: "youtube#video", videoId: video.id } } }),
    });
    if (!pl.ok) console.warn(`  playlist add failed (${pl.status})`);
  }

  return { videoId: video.id, url: `https://www.youtube.com/watch?v=${video.id}` };
}
