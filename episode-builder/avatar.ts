/**
 * HeyGen avatar clips driven by the episode's own ElevenLabs audio, so the
 * avatar lip-syncs to the same voice listeners hear.
 *
 *   POST {base}/v3/videos   { type: "avatar", avatar_id, audio_url, engine?, background? }
 *   GET  {base}/v3/videos/{video_id}  → data.status = completed → data.video_url
 *
 * Header: X-Api-Key. Audio must be at a public URL (we stage it in the
 * episode's GCS drafts folder) and at most 30 minutes long.
 * Field names follow HeyGen's v3 docs as of Dec 2026; if HeyGen changes
 * them, this is the only file to touch.
 */
import { createWriteStream } from "node:fs";
import { Readable } from "node:stream";
import { finished } from "node:stream/promises";
import { config } from "./config";

interface HeygenResponse {
  data?: { video_id?: string; id?: string; status?: string; video_url?: string; failure_code?: string; failure_message?: string };
  error?: { message?: string } | string | null;
}

async function heygen(pathname: string, init?: RequestInit): Promise<HeygenResponse> {
  const res = await fetch(`${config.heygen.baseUrl}${pathname}`, {
    ...init,
    headers: { "X-Api-Key": config.heygen.apiKey, "Content-Type": "application/json", Accept: "application/json", ...(init?.headers ?? {}) },
  });
  const body = (await res.json().catch(() => ({}))) as HeygenResponse;
  if (!res.ok) throw new Error(`HeyGen ${res.status} on ${pathname}: ${JSON.stringify(body).slice(0, 500)}`);
  return body;
}

export function heygenConfigured(): boolean {
  return Boolean(config.heygen.apiKey && config.heygen.avatarId);
}

export async function createAvatarVideo(audioUrl: string): Promise<string> {
  const body: Record<string, unknown> = {
    type: "avatar",
    avatar_id: config.heygen.avatarId,
    audio_url: audioUrl,
    background: { type: "color", value: config.heygen.background },
  };
  if (config.heygen.engine) body.engine = { type: config.heygen.engine };
  const res = await heygen("/v3/videos", { method: "POST", body: JSON.stringify(body) });
  const id = res.data?.video_id ?? res.data?.id;
  if (!id) throw new Error(`HeyGen did not return a video id: ${JSON.stringify(res).slice(0, 300)}`);
  return id;
}

/** Poll until done (up to ~40 minutes), then download to outFile. */
export async function waitAndDownload(videoId: string, outFile: string): Promise<void> {
  for (let i = 0; i < 160; i++) {
    const res = await heygen(`/v3/videos/${encodeURIComponent(videoId)}`);
    const status = res.data?.status;
    if (status === "completed" && res.data?.video_url) {
      const dl = await fetch(res.data.video_url);
      if (!dl.ok || !dl.body) throw new Error(`HeyGen download failed: ${dl.status}`);
      await finished(Readable.fromWeb(dl.body as import("node:stream/web").ReadableStream).pipe(createWriteStream(outFile)));
      return;
    }
    if (status === "failed") throw new Error(`HeyGen video ${videoId} failed: ${res.data?.failure_code ?? ""} ${res.data?.failure_message ?? ""}`);
    await new Promise((r) => setTimeout(r, 15_000));
  }
  throw new Error(`HeyGen video ${videoId} was not ready after 40 minutes`);
}
