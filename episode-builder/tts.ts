/**
 * Step 3: voice. Renders the script with ElevenLabs, chunk by chunk.
 *
 * Two endpoints, chosen with ELEVENLABS_ENDPOINT:
 *  - "dialogue" (default): POST /v1/text-to-dialogue with an `inputs` array of
 *    { text, voice_id }. Handles one or two voices in one request.
 *  - "tts": POST /v1/text-to-speech/{voice_id}, one speaker per request, with
 *    request stitching (previous_request_ids) for smoother joins.
 *
 * Chunks never cross a segment boundary (bumpers go between segments) and
 * stay under ELEVENLABS_CHUNK_CHARS. Finished chunk files are reused on a
 * rerun, so a failed run doesn't pay for the same audio twice.
 */
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import path from "node:path";
import { config } from "./config";
import type { EpisodeScript, ScriptLine, SegmentId, Speaker } from "./write-script";

export interface AudioChunk {
  segment: SegmentId;
  index: number;
  lines: ScriptLine[];
  file: string;
  /** This chunk opens a new story inside its segment (a transition sound goes before it). */
  topicStart?: boolean;
}

function voiceFor(speaker: Speaker): string {
  if (speaker === "ANALYST" && config.analystVoiceId) return config.analystVoiceId;
  return config.hostVoiceId;
}

/** Split one long line at sentence boundaries so no single input exceeds the cap. */
function splitLongLine(line: ScriptLine, cap: number): ScriptLine[] {
  if (line.text.length <= cap) return [line];
  const sentences = line.text.match(/[^.!?]+[.!?]+["')\]]*\s*|[^.!?]+$/g) ?? [line.text];
  const out: ScriptLine[] = [];
  let buf = "";
  for (const s of sentences) {
    if (buf && buf.length + s.length > cap) {
      out.push({ ...line, text: buf.trim(), topic_start: out.length === 0 ? line.topic_start : false });
      buf = "";
    }
    buf += s;
  }
  if (buf.trim()) out.push({ ...line, text: buf.trim(), topic_start: out.length === 0 ? line.topic_start : false });
  return out;
}

export function planChunks(script: EpisodeScript, dir: string): AudioChunk[] {
  const cap = config.chunkChars;
  const chunks: AudioChunk[] = [];
  let n = 0;
  for (const seg of script.segments) {
    let current: ScriptLine[] = [];
    let size = 0;
    let first = true;
    const flush = () => {
      if (!current.length) return;
      n += 1;
      // A chunk that starts on a marked topic switch (not the segment's first line) gets a transition sound.
      const topicStart = !first && Boolean(current[0].topic_start);
      // The text hash in the name keeps a rerun from reusing audio whose words have changed.
      const hash = createHash("sha1").update(current.map((l) => `${l.speaker}:${l.text}`).join("\n")).digest("hex").slice(0, 8);
      const file = path.join(dir, `chunk-${String(n).padStart(3, "0")}-${seg.id}-${hash}.mp3`);
      chunks.push({ segment: seg.id, index: n, lines: current, file, topicStart });
      current = [];
      size = 0;
      first = false;
    };
    for (const raw of seg.lines) {
      for (const line of splitLongLine(raw, cap)) {
        // The plain TTS endpoint takes one voice per request.
        const speakerChange = config.elevenEndpoint === "tts" && current.length > 0 && current[0].speaker !== line.speaker;
        // Cut the audio at each marked topic switch so the transition sound lands exactly between stories.
        const topicSwitch = config.sfx.enabled && current.length > 0 && Boolean(line.topic_start);
        if (size + line.text.length > cap || speakerChange || topicSwitch) flush();
        current.push(line);
        size += line.text.length;
      }
    }
    flush();
  }
  return chunks;
}

async function postAudio(url: string, body: unknown): Promise<{ audio: Buffer; requestId: string | null }> {
  for (let attempt = 1; ; attempt++) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "xi-api-key": config.elevenApiKey, "Content-Type": "application/json", Accept: "audio/mpeg" },
      body: JSON.stringify(body),
    });
    if (res.ok) {
      return { audio: Buffer.from(await res.arrayBuffer()), requestId: res.headers.get("request-id") };
    }
    const detail = (await res.text()).slice(0, 500);
    const retryable = res.status === 429 || res.status >= 500;
    if (!retryable || attempt >= 5) {
      throw new Error(`ElevenLabs ${res.status} on ${new URL(url).pathname}: ${detail}`);
    }
    const waitMs = Math.min(60_000, 2 ** attempt * 1000);
    console.warn(`  ElevenLabs ${res.status}; retrying in ${waitMs / 1000}s (attempt ${attempt}/5)`);
    await new Promise((r) => setTimeout(r, waitMs));
  }
}

export async function renderAudio(script: EpisodeScript, dir: string): Promise<AudioChunk[]> {
  if (!config.elevenApiKey) throw new Error("ELEVENLABS_API_KEY is not set");
  if (!config.hostVoiceId) throw new Error("ELEVENLABS_VOICE_ID is not set");
  mkdirSync(dir, { recursive: true });

  const chunks = planChunks(script, dir);
  const fmt = encodeURIComponent(config.elevenOutputFormat);
  // Request stitching only makes sense within one voice, so track ids per voice.
  const previousIds = new Map<string, string[]>();
  const idsFor = (voice: string) => previousIds.get(voice) ?? previousIds.set(voice, []).get(voice)!;
  const idLog = path.join(dir, "request-ids.json");
  const savedIds: Record<string, string> = existsSync(idLog) ? JSON.parse(readFileSync(idLog, "utf8")) : {};

  for (const chunk of chunks) {
    const name = path.basename(chunk.file);
    if (existsSync(chunk.file) && statSync(chunk.file).size > 1000) {
      console.log(`  reuse ${name}`);
      if (savedIds[name]) idsFor(voiceFor(chunk.lines[0].speaker)).push(savedIds[name]);
      continue;
    }
    const chars = chunk.lines.reduce((n, l) => n + l.text.length, 0);
    console.log(`  render ${name} (${chars} chars, ${config.elevenEndpoint})`);

    let result: { audio: Buffer; requestId: string | null };
    if (config.elevenEndpoint === "dialogue") {
      result = await postAudio(`${config.elevenBaseUrl}/v1/text-to-dialogue?output_format=${fmt}`, {
        model_id: config.elevenModel,
        inputs: chunk.lines.map((l) => ({ text: l.text, voice_id: voiceFor(l.speaker) })),
      });
    } else {
      const voice = voiceFor(chunk.lines[0].speaker);
      result = await postAudio(`${config.elevenBaseUrl}/v1/text-to-speech/${voice}?output_format=${fmt}`, {
        text: chunk.lines.map((l) => l.text).join("\n\n"),
        model_id: config.elevenModel,
        previous_request_ids: idsFor(voice).slice(-3),
      });
    }
    writeFileSync(chunk.file, result.audio);
    if (result.requestId) {
      idsFor(voiceFor(chunk.lines[0].speaker)).push(result.requestId);
      savedIds[name] = result.requestId;
      writeFileSync(idLog, JSON.stringify(savedIds, null, 2));
    }
  }
  return chunks;
}

export function totalCharacters(script: EpisodeScript): number {
  return script.segments.flatMap((s) => s.lines).reduce((n, l) => n + l.text.length, 0);
}
