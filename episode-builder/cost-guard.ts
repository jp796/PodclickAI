/** Spending safeguards run before CI generation and before voice synthesis. */
import { Storage } from "@google-cloud/storage";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { EpisodeScript } from "./write-script";

export const MAX_BUCKET_BYTES = 20 * 1024 ** 3;
export const MAX_DAILY_ATTEMPTS = 2;
export const MAX_AUDIO_CHARACTERS = 45_000;
const GENERATION_STAGES = new Set(["all", "research", "script", "audio", "video"]);

export interface BudgetStore {
  objectSizes(): Promise<unknown[]>;
  /** Atomic create only: false means this attempt slot was already claimed. */
  claim(name: string): Promise<boolean>;
}

export function mountainDay(now = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Denver", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(now);
  const value = (type: string) => parts.find((part) => part.type === type)!.value;
  return `${value("year")}-${value("month")}-${value("day")}`;
}

/** Read errors and malformed size metadata deny generation; never assume zero. */
export async function enforceCloudBudget(store: BudgetStore, stage: string, now = new Date()): Promise<{ bytes: number; attempt: number | null; day: string }> {
  if (![...GENERATION_STAGES, "kit", "release", "publish"].includes(stage)) throw new Error("Unknown pipeline stage");
  const sizes = await store.objectSizes();
  let bytes = 0;
  for (const raw of sizes) {
    if (!(typeof raw === "number" || (typeof raw === "string" && /^\d+$/.test(raw)))) throw new Error("Storage budget unavailable: invalid object size");
    const size = Number(raw);
    if (!Number.isSafeInteger(size) || size < 0) throw new Error("Storage budget unavailable: invalid object size");
    bytes += size;
    if (!Number.isSafeInteger(bytes) || bytes >= MAX_BUCKET_BYTES) throw new Error("Storage budget reached: bucket must remain below 20 GiB");
  }
  const day = mountainDay(now);
  if (!GENERATION_STAGES.has(stage)) return { bytes, attempt: null, day };
  // The actual run day is deliberate: changing the requested episode date or
  // using --force must not create another spending allowance.
  for (let attempt = 1; attempt <= MAX_DAILY_ATTEMPTS; attempt++) {
    if (await store.claim(`checks/generation/${day}/attempt-${attempt}.json`)) return { bytes, attempt, day };
  }
  throw new Error(`Generation budget reached: ${MAX_DAILY_ATTEMPTS} attempts already claimed for ${day} Mountain time`);
}

export function gcsBudgetStore(bucketName: string): BudgetStore {
  if (!bucketName) throw new Error("PODCLICK_GCS_BUCKET is required for the storage/spending check");
  const bucket = new Storage().bucket(bucketName);
  return {
    async objectSizes() {
      const [files] = await bucket.getFiles();
      return files.map((file) => file.metadata.size);
    },
    async claim(name) {
      try {
        await bucket.file(name).save(JSON.stringify({ claimedAt: new Date().toISOString() }), {
          resumable: false, contentType: "application/json", preconditionOpts: { ifGenerationMatch: 0 },
        });
        return true;
      } catch (error) {
        if ((error as { code?: number }).code === 412) return false;
        throw error;
      }
    },
  };
}

/** Validate cached/model-produced JSON before any paid ElevenLabs request. */
export function assertAudioBudget(script: unknown): asserts script is EpisodeScript {
  const s = script as EpisodeScript | null;
  const fail = () => { throw new Error("Malformed audio script; voice generation blocked"); };
  if (!s || typeof s !== "object" || typeof s.title !== "string" || !s.title.trim() ||
      typeof s.description !== "string" || typeof s.show_notes_markdown !== "string" ||
      !Array.isArray(s.sources) || !Array.isArray(s.segments) || !s.segments.length) return fail();
  if (s.sources.some((source) => !source || typeof source.title !== "string" || typeof source.url !== "string" || !/^https?:\/\//.test(source.url))) return fail();
  let characters = 0;
  const ids = new Set(["cold_open", "headlines", "main_event", "do_this_today", "sign_off"]);
  for (const segment of s.segments) {
    if (!segment || !ids.delete(segment.id) || !Array.isArray(segment.lines) || !segment.lines.length) return fail();
    for (const line of segment.lines) {
      if (!line || !["HOST", "ANALYST"].includes(line.speaker) || typeof line.text !== "string" || !line.text.trim() ||
          !Number.isInteger(line.source_ref) || line.source_ref < -1 || line.source_ref >= s.sources.length ||
          typeof line.lower_third !== "string" || (line.topic_start !== undefined && typeof line.topic_start !== "boolean")) return fail();
      characters += line.text.length;
      if (characters > MAX_AUDIO_CHARACTERS) throw new Error(`Audio budget exceeded: maximum ${MAX_AUDIO_CHARACTERS} characters per episode`);
    }
  }
  if (ids.size) return fail();
}

async function main() {
  const index = process.argv.indexOf("--stage");
  const stage = index >= 0 ? process.argv[index + 1] : "all";
  const result = await enforceCloudBudget(gcsBudgetStore(process.env.PODCLICK_GCS_BUCKET ?? ""), stage);
  console.log(`PASS — storage ${(result.bytes / 1024 ** 3).toFixed(3)} / 20 GiB; ${result.attempt === null ? "no generation requested" : `generation attempt ${result.attempt}/2 for ${result.day} Mountain`}`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => { console.error(error instanceof Error ? error.message : "Cost guard failed"); process.exitCode = 1; });
}
