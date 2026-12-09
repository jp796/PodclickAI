/**
 * Storage for drafts and (optionally) our own RSS feed, on Google Cloud Storage.
 *
 * The Success Agent Podcast feed is on Buzzsprout, and Podclick (JP's app,
 * jp796/PodclickAI) is already wired to it, so the daily audio goes there
 * through Podclick using the upload kit (see run.ts). The own-feed functions
 * here are only used when PODCLICK_RSS_FEED=true.
 *
 * Bucket layout:
 *   drafts/<date>/episode.mp3, episode.mp4, thumbnail.jpg, upload-kit.md, script.json, …
 *   drafts/<date>/avatar/*.mp3   (audio HeyGen lip-syncs to)
 *   episodes/<date>.mp3, episodes/<date>.txt, episodes.json, feed.xml   (own feed only)
 *
 * Auth: Application Default Credentials (in GitHub Actions, the repo's
 * Workload Identity Federation service account).
 */
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { Storage } from "@google-cloud/storage";
import { config, publicUrl } from "./config";

export interface PublishedEpisode {
  date: string;
  day: number;
  title: string;
  description: string;
  showNotesMarkdown: string;
  audioUrl: string;
  audioBytes: number;
  durationSeconds: number;
  transcriptUrl: string;
  guid: string;
  pubDate: string;
}

function bucket() {
  if (!config.bucket) throw new Error("PODCLICK_GCS_BUCKET is not set");
  return new Storage().bucket(config.bucket);
}

export const DRAFT_FILES = [
  "episode.mp3",
  "episode.mp4",
  "thumbnail.jpg",
  "upload-kit.md",
  "buzzsprout.json",
  "script.json",
  "transcript.txt",
  "show-notes.md",
  "research.md",
  "timeline.json",
  "chunks.json",
] as const;

export const MAX_DRAFT_BYTES = 1024 * 1024 * 1024;

/** Upload draft files to private storage. Return diagnostic paths, not bearer URLs. */
export async function uploadDraft(date: string, dir: string): Promise<string[]> {
  const bytes = DRAFT_FILES.reduce((sum, name) => {
    const local = path.join(dir, name);
    return sum + (existsSync(local) ? statSync(local).size : 0);
  }, 0);
  if (bytes > MAX_DRAFT_BYTES) {
    throw new Error("Draft exceeds the 1 GiB per-episode storage limit; nothing uploaded");
  }
  const b = bucket();
  const urls: string[] = [];
  for (const name of DRAFT_FILES) {
    const local = path.join(dir, name);
    if (!existsSync(local)) continue;
    const dest = `drafts/${date}/${name}`;
    await b.upload(local, { destination: dest, resumable: name.endsWith(".mp4"), metadata: { cacheControl: "no-cache" } });
    urls.push(`gs://${config.bucket}/${dest}`);
  }
  return urls;
}

export async function downloadDraft(date: string, dir: string): Promise<void> {
  const b = bucket();
  for (const name of DRAFT_FILES) {
    const file = b.file(`drafts/${date}/${name}`);
    const [exists] = await file.exists();
    if (exists) await file.download({ destination: path.join(dir, name) });
  }
}

/** Give HeyGen time-limited access to this one audio clip; the bucket stays private. */
export async function stageAvatarAudio(date: string, mp3: string): Promise<string> {
  const dest = `drafts/${date}/avatar/${path.basename(mp3)}`;
  const b = bucket();
  await b.upload(mp3, { destination: dest, resumable: false, metadata: { contentType: "audio/mpeg", cacheControl: "no-cache" } });
  const [url] = await b.file(dest).getSignedUrl({
    version: "v4",
    action: "read",
    expires: Date.now() + 2 * 60 * 60 * 1000,
  });
  return url;
}

async function readIndex(): Promise<PublishedEpisode[]> {
  const file = bucket().file("episodes.json");
  const [exists] = await file.exists();
  if (!exists) return [];
  const [buf] = await file.download();
  return JSON.parse(buf.toString("utf8")) as PublishedEpisode[];
}

export async function publishEpisode(input: {
  date: string;
  day: number;
  title: string;
  description: string;
  showNotesMarkdown: string;
  audioFile: string;
  transcriptFile: string;
  durationSeconds: number;
}): Promise<PublishedEpisode> {
  const b = bucket();
  const audioPath = `episodes/${input.date}.mp3`;
  const transcriptPath = `episodes/${input.date}.txt`;
  await b.upload(input.audioFile, { destination: audioPath, resumable: true, metadata: { contentType: "audio/mpeg", cacheControl: "public, max-age=86400" } });
  await b.upload(input.transcriptFile, { destination: transcriptPath, resumable: false, metadata: { contentType: "text/plain; charset=utf-8" } });

  // Publish time: 6:00 a.m. in the show's timezone on the episode date (approximated as UTC-7).
  const episode: PublishedEpisode = {
    date: input.date,
    day: input.day,
    title: input.title,
    description: input.description,
    showNotesMarkdown: input.showNotesMarkdown,
    audioUrl: publicUrl(audioPath),
    audioBytes: statSync(input.audioFile).size,
    durationSeconds: input.durationSeconds,
    transcriptUrl: publicUrl(transcriptPath),
    guid: `podclick-${input.date}`,
    pubDate: new Date(`${input.date}T13:00:00Z`).toUTCString(),
  };

  const index = (await readIndex()).filter((e) => e.date !== input.date);
  index.unshift(episode);
  index.sort((a, b2) => b2.date.localeCompare(a.date));

  await b.file("episodes.json").save(JSON.stringify(index, null, 2), { contentType: "application/json", resumable: false, metadata: { cacheControl: "no-cache" } });
  await b.file("feed.xml").save(buildFeed(index), { contentType: "application/rss+xml; charset=utf-8", resumable: false, metadata: { cacheControl: "public, max-age=300" } });
  return episode;
}

function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&apos;");
}

/** Minimal markdown → HTML for show notes (links, bullets, headings, paragraphs). */
function notesToHtml(md: string): string {
  const inline = (t: string) => esc(t).replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2">$1</a>');
  const out: string[] = [];
  let inList = false;
  for (const raw of md.split("\n")) {
    const line = raw.trim();
    const bullet = /^[-*]\s+(.*)$/.exec(line) ?? /^\d+\.\s+(.*)$/.exec(line);
    if (bullet) {
      if (!inList) out.push("<ul>");
      inList = true;
      out.push(`<li>${inline(bullet[1])}</li>`);
      continue;
    }
    if (inList) {
      out.push("</ul>");
      inList = false;
    }
    if (!line) continue;
    const heading = /^#+\s+(.*)$/.exec(line);
    out.push(heading ? `<p><strong>${inline(heading[1])}</strong></p>` : `<p>${inline(line)}</p>`);
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

export function buildFeed(episodes: PublishedEpisode[]): string {
  const s = config.show;
  const items = episodes
    .map(
      (e) => `    <item>
      <title>${esc(e.title)}</title>
      <description><![CDATA[<p>${esc(e.description)}</p>${notesToHtml(e.showNotesMarkdown)}]]></description>
      <itunes:summary>${esc(e.description)}</itunes:summary>
      <enclosure url="${esc(e.audioUrl)}" length="${e.audioBytes}" type="audio/mpeg"/>
      <guid isPermaLink="false">${esc(e.guid)}</guid>
      <pubDate>${e.pubDate}</pubDate>
      <itunes:duration>${e.durationSeconds}</itunes:duration>
      <itunes:episode>${e.day}</itunes:episode>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>false</itunes:explicit>
      <podcast:transcript url="${esc(e.transcriptUrl)}" type="text/plain"/>
    </item>`,
    )
    .join("\n");

  return `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:podcast="https://podcastindex.org/namespace/1.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>${esc(s.title)}</title>
    <link>${esc(s.siteUrl)}</link>
    <atom:link href="${esc(publicUrl("feed.xml"))}" rel="self" type="application/rss+xml"/>
    <language>${s.language}</language>
    <description>${esc(s.subtitle)} Researched and voiced with AI tools, reviewed by a person.</description>
    <itunes:subtitle>${esc(s.subtitle)}</itunes:subtitle>
    <itunes:author>${esc(s.author)}</itunes:author>
    <itunes:owner><itunes:name>${esc(s.author)}</itunes:name>${s.ownerEmail ? `<itunes:email>${esc(s.ownerEmail)}</itunes:email>` : ""}</itunes:owner>
    ${s.imageUrl ? `<itunes:image href="${esc(s.imageUrl)}"/>` : "<!-- set PODCLICK_SHOW_IMAGE_URL (3000x3000 JPG/PNG) before submitting to Apple -->"}
    <itunes:category text="${esc(s.category)}"><itunes:category text="${esc(s.subcategory)}"/></itunes:category>
    <itunes:explicit>false</itunes:explicit>
    <itunes:type>episodic</itunes:type>
${items}
  </channel>
</rss>
`;
}

export function readText(file: string): string {
  return readFileSync(file, "utf8");
}
