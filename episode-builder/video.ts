/**
 * Step 4b: video. Turns the finished audio into a 1920×1080 MP4 in the style
 * of a daily news-brief channel: full-screen article screenshots while a
 * story is discussed, the host (HeyGen avatar or a branded host card) for
 * openers, analysis and the sign-off, a caption bar, and branded title,
 * segment and end cards over the music.
 *
 * Inputs (written by the audio step): episode.mp3, timeline.json, chunks.json.
 * Outputs: episode.mp4, thumbnail.jpg, video/ (stills, shots, avatar clips).
 */
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { run, type TimelinePiece } from "./assemble";
import { createAvatarVideo, heygenConfigured, waitAndDownload } from "./avatar";
import { config } from "./config";
import { stageAvatarAudio } from "./publish";
import type { AudioChunk } from "./tts";
import {
  captureArticle,
  openBrowser,
  renderEndCard,
  renderHostCard,
  renderSegmentCard,
  renderStoryFrame,
  renderThumbnail,
  renderTitleCard,
} from "./visuals";
import type { EpisodeScript, ScriptLine, SegmentId } from "./write-script";

export const SEGMENT_LABELS: Record<SegmentId, string> = {
  cold_open: "Cold Open",
  headlines: "The Headlines",
  main_event: "The Main Event",
  do_this_today: "Do This Today",
  sign_off: "Sign-off",
};

export interface LineTiming {
  segment: SegmentId;
  line: ScriptLine;
  start: number;
  end: number;
}

/** Spread each voice chunk's duration across its lines by character count. */
export function lineTimings(timeline: TimelinePiece[], chunks: AudioChunk[]): LineTiming[] {
  const byIndex = new Map(chunks.map((c) => [c.index, c]));
  const out: LineTiming[] = [];
  for (const piece of timeline) {
    if (piece.kind !== "voice" || piece.chunkIndex === undefined) continue;
    const chunk = byIndex.get(piece.chunkIndex);
    if (!chunk) continue;
    const total = chunk.lines.reduce((n, l) => n + l.text.length, 0) || 1;
    let acc = 0;
    for (const line of chunk.lines) {
      const start = piece.start + (piece.duration * acc) / total;
      acc += line.text.length;
      out.push({ segment: chunk.segment, line, start, end: piece.start + (piece.duration * acc) / total });
    }
  }
  return out;
}

export interface Chapter {
  start: number;
  label: string;
}

/** Chapters: one per segment, plus one per headline story (≥ 10 s apart, as YouTube requires). */
export function buildChapters(timeline: TimelinePiece[], timings: LineTiming[], script: EpisodeScript): Chapter[] {
  const chapters: Chapter[] = [{ start: 0, label: SEGMENT_LABELS.cold_open }];
  let lastSeg: SegmentId = "cold_open";
  let lastRef = -2;
  for (const t of timings) {
    if (t.segment !== lastSeg) {
      // Start the chapter at the bumper/silence before the segment when there is one.
      const lead = timeline.find((p) => p.segment === t.segment && p.kind !== "voice");
      chapters.push({ start: lead ? lead.start : t.start, label: SEGMENT_LABELS[t.segment] });
      lastSeg = t.segment;
      lastRef = -2;
    }
    if (t.segment === "headlines" && t.line.source_ref >= 0 && t.line.source_ref !== lastRef) {
      const title = t.line.lower_third || script.sources[t.line.source_ref]?.title || "";
      if (title) chapters.push({ start: t.start, label: `Headlines: ${title}`.slice(0, 90) });
    }
    if (t.line.source_ref >= 0) lastRef = t.line.source_ref;
  }
  // Keep chapters at least 10 s apart; a later chapter that lands too close replaces the earlier label.
  const kept: Chapter[] = [];
  for (const c of chapters) {
    const prev = kept[kept.length - 1];
    if (!prev || c.start - prev.start >= 10) kept.push({ ...c });
    else if (prev.start === 0) prev.label = `${prev.label} + ${c.label}`;
  }
  return kept;
}

// ── Shot planning ────────────────────────────────────────────────────────────

type Visual =
  | { kind: "title" }
  | { kind: "segment"; label: string }
  | { kind: "end" }
  | { kind: "host"; segmentLabel: string; caption: string }
  | { kind: "story"; ref: number; caption: string };

interface Shot {
  start: number;
  end: number;
  visual: Visual;
  avatar?: { file: string; offset: number };
}

interface AvatarClip {
  start: number;
  end: number;
  file: string;
}

const visualKey = (v: Visual) => JSON.stringify(v);

function visualEvents(timeline: TimelinePiece[], timings: LineTiming[]): { start: number; visual: Visual }[] {
  const events: { start: number; visual: Visual }[] = [];
  for (const p of timeline) {
    if (p.kind === "intro") events.push({ start: p.start, visual: { kind: "title" } });
    if ((p.kind === "bumper" || p.kind === "sfx") && p.segment) events.push({ start: p.start, visual: { kind: "segment", label: SEGMENT_LABELS[p.segment] } });
    if (p.kind === "outro") events.push({ start: p.start, visual: { kind: "end" } });
  }
  let caption = "";
  let seg: SegmentId | null = null;
  for (const t of timings) {
    if (t.segment !== seg) {
      seg = t.segment;
      caption = "";
    }
    if (t.line.lower_third.trim()) caption = t.line.lower_third.trim();
    const visual: Visual =
      t.line.source_ref >= 0
        ? { kind: "story", ref: t.line.source_ref, caption }
        : { kind: "host", segmentLabel: SEGMENT_LABELS[t.segment], caption };
    events.push({ start: t.start, visual });
  }
  events.sort((a, b) => a.start - b.start);
  // Merge consecutive identical visuals.
  return events.filter((e, i) => i === 0 || visualKey(e.visual) !== visualKey(events[i - 1].visual));
}

function planShots(events: { start: number; visual: Visual }[], total: number, avatars: AvatarClip[]): Shot[] {
  const shots: Shot[] = [];
  events.forEach((e, i) => {
    const end = i + 1 < events.length ? events[i + 1].start : total;
    if (end <= e.start) return;
    // Split the shot at avatar clip boundaries.
    const cuts = new Set([e.start, end]);
    for (const a of avatars) for (const t of [a.start, a.end]) if (t > e.start && t < end) cuts.add(t);
    const points = [...cuts].sort((a, b) => a - b);
    for (let k = 0; k + 1 < points.length; k++) {
      const s = points[k];
      const en = points[k + 1];
      const clip = avatars.find((a) => s >= a.start - 1e-3 && en <= a.end + 1e-3);
      const avatarUsable = clip && (e.visual.kind === "host" || e.visual.kind === "story");
      shots.push({ start: s, end: en, visual: e.visual, ...(avatarUsable ? { avatar: { file: clip.file, offset: s - clip.start } } : {}) });
    }
  });
  // Fold shots shorter than 1.2 s into the previous shot.
  const merged: Shot[] = [];
  for (const s of shots) {
    const prev = merged[merged.length - 1];
    if (prev && s.end - s.start < 1.2) prev.end = s.end;
    else merged.push({ ...s });
  }
  return merged;
}

/** Which stretches get an avatar clip, per PODCLICK_AVATAR_MODE. */
function avatarWindows(timings: LineTiming[]): { start: number; end: number }[] {
  const mode = config.video.avatarMode;
  if (mode === "none" || !timings.length) return [];
  if (mode === "intro-outro") return introOutroWindows(timings, config.video.avatarIntroSeconds, config.video.avatarOutroSeconds);
  const windows: { start: number; end: number }[] = [];
  const segments = [...new Set(timings.map((t) => t.segment))];
  for (const seg of segments) {
    const lines = timings.filter((t) => t.segment === seg);
    const start = lines[0].start;
    const segEnd = lines[lines.length - 1].end;
    if (mode === "full" || seg === "cold_open" || seg === "sign_off") {
      windows.push({ start, end: segEnd });
      continue;
    }
    // Bookends: the segment's first ~N seconds, extended to the end of the line in progress (max +15 s).
    const target = start + config.video.avatarSecondsPerSegment;
    const lineEnd = lines.find((l) => l.end >= target)?.end ?? segEnd;
    windows.push({ start, end: Math.min(segEnd, lineEnd <= target + 15 ? lineEnd : target) });
  }
  // Merge windows that touch (cold open → headlines opener).
  windows.sort((a, b) => a.start - b.start);
  const merged: { start: number; end: number }[] = [];
  for (const w of windows) {
    const prev = merged[merged.length - 1];
    if (prev && w.start - prev.end < 2) prev.end = Math.max(prev.end, w.end);
    else merged.push({ ...w });
  }
  return merged;
}

/**
 * Avatar on the first ~introSeconds and the last ~outroSeconds of voice: HeyGen
 * bills per minute, so this caps it near 3 minutes a day. Each edge snaps to the
 * nearest line boundary so a cut never lands mid-sentence; if the two windows
 * would meet (a short episode), it becomes one.
 */
export function introOutroWindows(timings: LineTiming[], introSeconds: number, outroSeconds: number): { start: number; end: number }[] {
  if (!timings.length) return [];
  const first = timings[0].start;
  const last = timings[timings.length - 1].end;
  const ends = timings.map((t) => t.end);
  const starts = timings.map((t) => t.start);
  const nearest = (xs: number[], target: number) => xs.reduce((best, x) => (Math.abs(x - target) < Math.abs(best - target) ? x : best), xs[0]);

  const introEnd = introSeconds > 0 ? nearest(ends, first + introSeconds) : first;
  const outroStart = outroSeconds > 0 ? nearest(starts, last - outroSeconds) : last;
  if (outroStart - introEnd < 2) return [{ start: first, end: last }];
  const windows: { start: number; end: number }[] = [];
  if (introEnd > first) windows.push({ start: first, end: introEnd });
  if (outroStart < last) windows.push({ start: outroStart, end: last });
  return windows;
}

async function renderAvatars(date: string, episodeMp3: string, windows: { start: number; end: number }[], dir: string): Promise<AvatarClip[]> {
  if (!windows.length) return [];
  if (!heygenConfigured()) {
    console.warn("  HEYGEN_API_KEY / HEYGEN_AVATAR_ID not set: using the host card instead of an avatar");
    return [];
  }
  if (!config.bucket) {
    console.warn("  PODCLICK_GCS_BUCKET not set: HeyGen needs a public audio URL, so no avatar this time");
    return [];
  }
  const clips: AvatarClip[] = [];
  await Promise.all(
    windows.map(async (w, k) => {
      const mp4 = path.join(dir, `avatar-${k}.mp4`);
      if (!existsSync(mp4)) {
        const mp3 = path.join(dir, `avatar-${k}.mp3`);
        run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", "-ss", w.start.toFixed(3), "-t", (w.end - w.start).toFixed(3), "-i", episodeMp3, "-c:a", "libmp3lame", "-b:a", "128k", mp3]);
        const url = await stageAvatarAudio(date, mp3);
        console.log(`  HeyGen clip ${k}: ${(w.end - w.start).toFixed(0)} s`);
        const id = await createAvatarVideo(url);
        await waitAndDownload(id, mp4);
      }
      clips.push({ ...w, file: mp4 });
    }),
  ).catch((err) => {
    console.warn(`  avatar step failed, falling back to host cards: ${err instanceof Error ? err.message : err}`);
    clips.length = 0;
  });
  return clips.sort((a, b) => a.start - b.start);
}

// ── Encoding ────────────────────────────────────────────────────────────────

const ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", "-an"];

function encodeShot(still: string, frames: number, shot: Shot, out: string) {
  const fps = config.video.fps;
  const zoom = config.video.zoom && shot.visual.kind !== "segment";
  // Slow push-in over the shot (max ~5%), from a 1.5× source to avoid shimmer.
  const bg = zoom
    ? `scale=2880:1620,zoompan=z='1+0.05*on/${Math.max(frames, 1)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=${frames}:s=1920x1080:fps=${fps}`
    : `scale=1920:1080,fps=${fps}`;
  const stillInput = zoom ? ["-i", still] : ["-loop", "1", "-i", still];

  if (shot.avatar && shot.visual.kind === "host") {
    // Avatar full-frame.
    run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", "-ss", shot.avatar.offset.toFixed(3), "-i", shot.avatar.file, "-frames:v", String(frames),
      "-vf", `fps=${fps},tpad=stop_mode=clone:stop_duration=5,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=${config.heygen.background}`, ...ENC, out]);
    return;
  }
  if (shot.avatar) {
    // Article full-frame with the avatar picture-in-picture, bottom right.
    const accent = config.video.brandAccent.replace("#", "0x");
    run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", ...stillInput, "-ss", shot.avatar.offset.toFixed(3), "-i", shot.avatar.file,
      "-filter_complex", `[0:v]${bg}[bg];[1:v]fps=${fps},tpad=stop_mode=clone:stop_duration=5,scale=-2:400,crop=400:400,pad=412:412:6:6:color=${accent}[pip];[bg][pip]overlay=W-w-56:H-h-56:shortest=0[v]`,
      "-map", "[v]", "-frames:v", String(frames), ...ENC, out]);
    return;
  }
  run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", ...stillInput, "-vf", `${bg},format=yuv420p`, "-frames:v", String(frames), ...ENC, out]);
}

export async function buildVideo(o: {
  date: string;
  day: number;
  dateLabel: string;
  dir: string;
  script: EpisodeScript;
  timeline: TimelinePiece[];
  chunks: AudioChunk[];
  tomorrowTitle: string | null;
}): Promise<{ file: string; thumbnail: string; seconds: number; shots: number }> {
  const vdir = path.join(o.dir, "video");
  mkdirSync(path.join(vdir, "stills"), { recursive: true });
  mkdirSync(path.join(vdir, "shots"), { recursive: true });
  const episodeMp3 = path.join(o.dir, "episode.mp3");
  const last = o.timeline[o.timeline.length - 1];
  const total = last.start + last.duration;

  const timings = lineTimings(o.timeline, o.chunks);
  const windows = avatarWindows(timings);
  const avatarSeconds = windows.reduce((n, w) => n + (w.end - w.start), 0);
  console.log(`  avatar mode ${config.video.avatarMode}: ${(avatarSeconds / 60).toFixed(1)} min in ${windows.length} clip(s)`);
  const avatarsP = renderAvatars(o.date, episodeMp3, windows, vdir);

  const browser = await openBrowser();
  const stills = new Map<string, string>();
  try {
    // Article screenshots for every source the script puts on screen.
    const refs = [...new Set(timings.map((t) => t.line.source_ref).filter((r) => r >= 0))];
    const shotsByRef = new Map<number, string | null>();
    for (const ref of refs) {
      const src = o.script.sources[ref];
      const png = path.join(vdir, "stills", `source-${ref}.png`);
      const ok = existsSync(png) || (src ? await captureArticle(browser, src.url, png) : false);
      shotsByRef.set(ref, ok ? png : null);
      console.log(`  ${ok ? "screenshot" : "headline card"}: ${src?.url ?? `source ${ref}`}`);
    }

    const events = visualEvents(o.timeline, timings);
    let n = 0;
    for (const e of events) {
      const key = visualKey(e.visual);
      if (stills.has(key)) continue;
      const file = path.join(vdir, "stills", `frame-${String(++n).padStart(3, "0")}.png`);
      const v = e.visual;
      if (v.kind === "title") await renderTitleCard(browser, file, { day: o.day, dateLabel: o.dateLabel, title: o.script.title });
      else if (v.kind === "segment") await renderSegmentCard(browser, file, v.label);
      else if (v.kind === "end") await renderEndCard(browser, file, o.tomorrowTitle);
      else if (v.kind === "host") await renderHostCard(browser, file, { segmentLabel: v.segmentLabel, caption: v.caption });
      else {
        const src = o.script.sources[v.ref];
        await renderStoryFrame(browser, file, { screenshot: shotsByRef.get(v.ref) ?? null, title: src?.title ?? "", url: src?.url ?? "", caption: v.caption });
      }
      stills.set(key, file);
    }

    const thumbnail = path.join(o.dir, "thumbnail.jpg");
    await renderThumbnail(browser, thumbnail, { day: o.day, title: o.script.title });

    const avatars = await avatarsP;
    const shots = planShots(events, total + 0.5, avatars);
    const fps = config.video.fps;
    const list: string[] = [];
    shots.forEach((shot, i) => {
      const frames = Math.round(shot.end * fps) - Math.round(shot.start * fps);
      if (frames <= 0) return;
      const out = path.join(vdir, "shots", `shot-${String(i).padStart(4, "0")}.mp4`);
      encodeShot(stills.get(visualKey(shot.visual))!, frames, shot, out);
      list.push(`file '${out.replace(/'/g, "'\\''")}'`);
    });
    const listFile = path.join(vdir, "shots.txt");
    writeFileSync(listFile, list.join("\n"));

    const file = path.join(o.dir, "episode.mp4");
    run("ffmpeg", ["-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listFile, "-i", episodeMp3,
      "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", file]);
    return { file, thumbnail, seconds: Math.round(total), shots: list.length };
  } finally {
    await browser.close();
  }
}
