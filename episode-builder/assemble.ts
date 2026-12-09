/**
 * Step 4: assemble. Stitches the intro sting, voice chunks, segment bumpers,
 * topic-switch transition sounds and outro into one MP3, lays the background
 * music bed under the voice, loudness-normalizes it (-16 LUFS, the podcast
 * norm), and writes the timeline (when every piece starts) that the video
 * step and the chapter list use.
 */
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { config } from "./config";
import type { AudioChunk } from "./tts";
import type { SegmentId } from "./write-script";

export function run(cmd: string, args: string[]): string {
  const r = spawnSync(cmd, args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (r.status !== 0) throw new Error(`${cmd} failed (${r.status}): ${(r.stderr || "").slice(-2000)}`);
  return r.stdout;
}

export type PieceKind = "intro" | "bumper" | "sfx" | "outro" | "voice" | "silence";

export interface TimelinePiece {
  kind: PieceKind;
  start: number;
  duration: number;
  /** Audio file (absent for silence). */
  path?: string;
  /** Voice pieces: which chunk. Bumper/sfx/silence pieces at a segment change: the segment that follows. */
  chunkIndex?: number;
  segment?: SegmentId;
}

/**
 * The transition sound: the configured file, or a built-in short whoosh + blip
 * rendered once into `dir` with ffmpeg. null when transitions are off.
 */
export function transitionSound(dir: string): string | null {
  if (!config.sfx.enabled) return null;
  if (config.sfx.transition) return config.sfx.transition;
  const out = path.join(dir, "transition-builtin.mp3");
  if (!existsSync(out)) {
    run("ffmpeg", [
      "-y", "-hide_banner", "-loglevel", "error",
      "-f", "lavfi", "-i", "anoisesrc=d=0.7:c=pink:r=44100:a=0.5",
      "-f", "lavfi", "-i", "sine=f=1318:d=0.09:r=44100",
      "-filter_complex",
      // Airy whoosh that swells and falls, with a soft digital blip at its peak.
      "[0:a]highpass=f=700,lowpass=f=6500,afade=t=in:st=0:d=0.33:curve=exp,afade=t=out:st=0.33:d=0.37,volume=2.5[n];" +
        "[1:a]afade=t=out:st=0.03:d=0.06,volume=1.5,adelay=310:all=1[b];" +
        "[n][b]amix=inputs=2:duration=longest:normalize=0,aformat=channel_layouts=stereo[out]",
      "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "128k", out,
    ]);
  }
  return out;
}

export function planPieces(chunks: AudioChunk[], transition: string | null = null): Omit<TimelinePiece, "start" | "duration">[] {
  const pieces: Omit<TimelinePiece, "start" | "duration">[] = [];
  if (config.introMusic) pieces.push({ kind: "intro", path: config.introMusic });
  chunks.forEach((chunk, i) => {
    const prev = chunks[i - 1];
    if (prev && prev.segment !== chunk.segment) {
      // Segment change: the bumper if we have one, else the transition sound, else a short breath.
      // The hook after the cold open runs straight into the headlines.
      if (prev.segment === "cold_open") pieces.push({ kind: "silence", segment: chunk.segment });
      else if (config.bumperMusic) pieces.push({ kind: "bumper", path: config.bumperMusic, segment: chunk.segment });
      else if (transition) pieces.push({ kind: "sfx", path: transition, segment: chunk.segment });
      else pieces.push({ kind: "silence", segment: chunk.segment });
    } else if (prev && chunk.topicStart && transition) {
      // New story inside the segment: the transition sound.
      pieces.push({ kind: "sfx", path: transition });
    } else if (prev) {
      pieces.push({ kind: "silence" });
    }
    pieces.push({ kind: "voice", path: chunk.file, chunkIndex: chunk.index, segment: chunk.segment });
  });
  if (config.outroMusic) pieces.push({ kind: "outro", path: config.outroMusic });
  return pieces;
}

function silenceSeconds(p: Omit<TimelinePiece, "start" | "duration">): number {
  return p.segment ? 0.7 : 0.25;
}

export function assembleEpisode(chunks: AudioChunk[], outFile: string): { seconds: number; timeline: TimelinePiece[] } {
  const planned = planPieces(chunks, transitionSound(path.dirname(outFile)));
  const args: string[] = ["-y", "-hide_banner", "-loglevel", "error"];
  const timeline: TimelinePiece[] = [];
  let t = 0;
  for (const p of planned) {
    const duration = p.path ? probeExact(p.path) : silenceSeconds(p);
    timeline.push({ ...p, start: +t.toFixed(3), duration: +duration.toFixed(3) });
    t += duration;
    if (p.path) args.push("-i", p.path);
    else args.push("-f", "lavfi", "-t", String(duration), "-i", "anullsrc=r=44100:cl=stereo");
  }
  const norm = planned.map((_, i) => `[${i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a${i}]`);
  const concat = `${planned.map((_, i) => `[a${i}]`).join("")}concat=n=${planned.length}:v=0:a=1[cat]`;
  const parts = [...norm, concat];

  // Music bed: loops under everything between the intro sting and the outro,
  // fading in and out, at a fixed low level under the voice.
  const intro = timeline.find((p) => p.kind === "intro");
  const outro = timeline.find((p) => p.kind === "outro");
  const bedStart = intro ? intro.start + intro.duration - 1 : 0;
  const bedEnd = outro ? outro.start + 2 : t;
  const bedLength = bedEnd - bedStart;
  if (config.bedMusic && config.bedVolume > 0 && bedLength > 10) {
    const i = planned.length;
    args.push("-stream_loop", "-1", "-i", config.bedMusic);
    parts.push(
      `[${i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=0:${bedLength.toFixed(3)},asetpts=PTS-STARTPTS,` +
        `afade=t=in:d=2,afade=t=out:st=${(bedLength - 3).toFixed(3)}:d=3,volume=${config.bedVolume},adelay=${Math.round(bedStart * 1000)}:all=1[bed]`,
      "[cat][bed]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]",
      "[mix]loudnorm=I=-16:TP=-1.5:LRA=11[out]",
    );
  } else {
    parts.push("[cat]loudnorm=I=-16:TP=-1.5:LRA=11[out]");
  }
  const filter = parts.join(";");
  args.push("-filter_complex", filter, "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "128k", "-ar", "44100", outFile);
  run("ffmpeg", args);
  return { seconds: probeSeconds(outFile), timeline };
}

/** Duration in seconds, millisecond precision (exact for the constant-bitrate MP3s ElevenLabs returns). */
export function probeExact(file: string): number {
  const out = run("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", file]);
  return Number(out.trim());
}

export function probeSeconds(file: string): number {
  return Math.round(probeExact(file));
}

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return [h, m, sec].map((v) => String(v).padStart(2, "0")).join(":");
}

/** YouTube/Spotify chapter stamp: m:ss or h:mm:ss. */
export function chapterStamp(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}
