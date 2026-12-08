/**
 * One-time: make the topic-switch transition sound with ElevenLabs Sound Effects.
 *
 *   ELEVENLABS_API_KEY=… bun run make-sfx.ts [prompt] [seconds]
 *
 * Writes 4 takes to episode-builder/assets/transition-take-1..4.mp3. Listen,
 * rename the one you like to transition.mp3, and upload it next to the theme
 * cuts (gs://$PODCLICK_GCS_BUCKET/assets/). Without a transition.mp3 the
 * pipeline uses a built-in whoosh + blip, so this step is optional.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { config, PODCLICK_DIR } from "./config";

const prompt =
  process.argv[2] ??
  "Short clean tech transition: a soft airy whoosh rising into a crisp digital blip, modern news podcast, subtle, no music, no voice";
const seconds = Number(process.argv[3] ?? "1");

if (!config.elevenApiKey) {
  console.error("Set ELEVENLABS_API_KEY first.");
  process.exit(1);
}
const outDir = path.join(PODCLICK_DIR, "assets");
mkdirSync(outDir, { recursive: true });

for (let take = 1; take <= 4; take++) {
  const res = await fetch(`${config.elevenBaseUrl}/v1/sound-generation?output_format=mp3_44100_128`, {
    method: "POST",
    headers: { "xi-api-key": config.elevenApiKey, "Content-Type": "application/json", Accept: "audio/mpeg" },
    body: JSON.stringify({ text: prompt, duration_seconds: seconds, prompt_influence: 0.5 }),
  });
  if (!res.ok) {
    console.error(`ElevenLabs ${res.status}: ${(await res.text()).slice(0, 400)}`);
    process.exit(1);
  }
  const file = path.join(outDir, `transition-take-${take}.mp3`);
  writeFileSync(file, Buffer.from(await res.arrayBuffer()));
  console.log(`wrote ${path.relative(process.cwd(), file)}`);
}
console.log("Pick one, rename it to transition.mp3, then: gcloud storage cp transition.mp3 gs://$PODCLICK_GCS_BUCKET/assets/");
