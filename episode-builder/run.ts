/**
 * Podclick daily pipeline for the Success Agent Daily (Success Agent Podcast).
 * Run from episode-builder/ (cd episode-builder first):
 *
 *   bun run run.ts                    # today's episode, full run
 *   bun run run.ts --dry-run          # research + script only (no voice/video cost, no upload)
 *   bun run run.ts --date 2026-12-24  # produce a specific (e.g. holiday) episode
 *   bun run run.ts --stage publish --date 2026-12-14   # publish an approved draft
 *
 * Stages: research → script → audio → video → kit → release.
 * "release" publishes when PODCLICK_AUTO_PUBLISH=true; otherwise it uploads a
 * draft for review, and `--stage publish` publishes it.
 * Publishing = YouTube upload (API) + optional own RSS feed. The podcast feed
 * (Success Agent Podcast on Buzzsprout) goes through Podclick, which is already
 * wired to Buzzsprout: upload-kit.md has the files, title, description and
 * chapters to bring into Podclick.
 * Each stage reuses its output file if it exists (pass --force to redo).
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { assembleEpisode, chapterStamp, formatDuration, probeSeconds, type TimelinePiece } from "./assemble";
import { CALENDAR, CALENDAR_END, CALENDAR_START, type CalendarEntry, getCalendarEntry, SLOT_LABELS, validateCalendar, weekdayOf } from "./calendar";
import { estimateCostUsd } from "./claude";
import { config, episodeDir, todayInShowTz } from "./config";
import { assertAudioBudget } from "./cost-guard";
import { downloadDraft, publishEpisode, uploadDraft } from "./publish";
import { research } from "./research";
import { type AudioChunk, renderAudio, totalCharacters } from "./tts";
import { buildChapters, buildVideo, type Chapter, lineTimings } from "./video";
import { countWords, type EpisodeScript, scriptToTranscript, writeScript } from "./write-script";
import { uploadToYouTube, youtubeConfigured } from "./youtube";

type Stage = "all" | "research" | "script" | "audio" | "video" | "kit" | "release" | "publish";
const STAGES: Stage[] = ["all", "research", "script", "audio", "video", "kit", "release", "publish"];

function parseArgs(argv: string[]) {
  const get = (flag: string) => {
    const i = argv.indexOf(flag);
    return i >= 0 ? argv[i + 1] : undefined;
  };
  const stage = (get("--stage") ?? "all") as Stage;
  if (!STAGES.includes(stage)) throw new Error(`--stage must be one of ${STAGES.join(", ")}`);
  const date = get("--date") ?? todayInShowTz();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error("--date must be YYYY-MM-DD");
  return { stage, date, dryRun: argv.includes("--dry-run"), force: argv.includes("--force") };
}

const readJson = <T>(file: string): T => JSON.parse(readFileSync(file, "utf8")) as T;

function updateMeta(dir: string, patch: Record<string, unknown>) {
  const file = path.join(dir, "meta.json");
  const meta = existsSync(file) ? readJson<Record<string, unknown>>(file) : {};
  writeFileSync(file, JSON.stringify({ ...meta, ...patch }, null, 2));
}

const dateLabel = (date: string) =>
  new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

export function episodeTitle(script: EpisodeScript): string {
  return `${config.episodePrefix} | ${script.title}`;
}

/** The description used for YouTube and for the Buzzsprout episode (via Podclick). */
export function episodeDescription(entry: CalendarEntry, script: EpisodeScript, chapters: Chapter[]): string {
  const tools = ["Claude", "ElevenLabs", ...(config.video.enabled && config.video.avatarMode !== "none" && config.heygen.apiKey ? ["HeyGen"] : [])];
  return [
    script.description,
    "",
    chapters.length >= 3 ? ["Chapters", ...chapters.map((c) => `${chapterStamp(c.start)} ${c.label}`)].join("\n") : "",
    "",
    "Sources",
    ...script.sources.map((s) => `- ${s.title}: ${s.url}`),
    "",
    `Day ${entry.day} of the Success Agent Daily. Researched and voiced with AI tools (${tools.join(", ")}) and produced for ${config.hostName}. Not legal, tax or investment advice.`,
  ]
    .filter((l, i, a) => !(l === "" && a[i - 1] === ""))
    .join("\n");
}

async function main() {
  const { stage, date, dryRun, force } = parseArgs(process.argv.slice(2));
  const calendarProblems = validateCalendar();
  if (calendarProblems.length) throw new Error(`Calendar is invalid:\n${calendarProblems.join("\n")}`);

  const entry = getCalendarEntry(date);
  if (!entry) {
    const day = weekdayOf(date);
    const why = day === "Saturday" || day === "Sunday" ? `${day} is an interview-episode day` : `the run covers weekdays ${CALENDAR_START} → ${CALENDAR_END}`;
    console.log(`No Success Agent Daily episode for ${date} (${why}). Nothing to do.`);
    return;
  }
  const tomorrow = CALENDAR.find((e) => e.day === entry.day + 1) ?? null;
  const dir = episodeDir(date);
  mkdirSync(dir, { recursive: true });
  const f = (name: string) => path.join(dir, name);
  const want = (s: Stage) => stage === "all" || stage === s;
  const redo = (file: string) => force || !existsSync(f(file));
  console.log(`Success Agent Daily · Day ${entry.day} · ${date} · ${SLOT_LABELS[entry.slot]} · ${entry.title}`);

  // 1. Research
  if (want("research") && redo("research.md")) {
    console.log("→ research");
    const r = await research(entry, date);
    writeFileSync(f("research.md"), r.brief);
    updateMeta(dir, { day: entry.day, date, title: entry.title, researchUsage: r.usage, researchCostUsd: estimateCostUsd(r.usage) });
  }

  // 2. Script
  if (want("script") && redo("script.json")) {
    console.log("→ script");
    if (!existsSync(f("research.md"))) throw new Error("research.md missing; run the research stage first");
    const s = await writeScript(entry, date, readFileSync(f("research.md"), "utf8"));
    writeFileSync(f("script.json"), JSON.stringify(s.script, null, 2));
    writeFileSync(f("transcript.txt"), scriptToTranscript(s.script));
    writeFileSync(f("show-notes.md"), s.script.show_notes_markdown);
    const words = countWords(s.script);
    updateMeta(dir, { words, characters: totalCharacters(s.script), estMinutes: +(words / 155).toFixed(1), scriptUsage: s.usage, scriptCostUsd: estimateCostUsd(s.usage), scriptProblems: s.problems });
    console.log(`  ${words} words (~${(words / 155).toFixed(1)} min spoken), ${totalCharacters(s.script)} characters`);
    if (s.problems.length) console.warn(`  ⚠ script still has problems after revision:\n  - ${s.problems.join("\n  - ")}`);
  }

  if (dryRun) {
    console.log(`Dry run done. Review: ${dir}`);
    return;
  }

  // 3. Audio (also writes the timeline the video and chapters use)
  if (want("audio") && redo("episode.mp3")) {
    console.log("→ audio");
    const script = readJson<EpisodeScript>(f("script.json"));
    assertAudioBudget(script);
    const chunks = await renderAudio(script, f("chunks"));
    const { seconds, timeline } = assembleEpisode(chunks, f("episode.mp3"));
    writeFileSync(f("timeline.json"), JSON.stringify(timeline, null, 2));
    writeFileSync(f("chunks.json"), JSON.stringify(chunks, null, 2));
    updateMeta(dir, { durationSeconds: seconds, chunks: chunks.length });
    console.log(`  episode.mp3 ${formatDuration(seconds)}`);
    if (seconds < 28 * 60 || seconds > 34 * 60) console.warn("  ⚠ runtime is outside the 28–34 minute target");
  }

  // 4. Video
  if (want("video") && config.video.enabled && redo("episode.mp4")) {
    console.log("→ video");
    const v = await buildVideo({
      date,
      day: entry.day,
      dateLabel: dateLabel(date),
      dir,
      script: readJson<EpisodeScript>(f("script.json")),
      timeline: readJson<TimelinePiece[]>(f("timeline.json")),
      chunks: readJson<AudioChunk[]>(f("chunks.json")),
      tomorrowTitle: tomorrow?.title ?? null,
    });
    updateMeta(dir, { videoSeconds: v.seconds, videoShots: v.shots });
    console.log(`  episode.mp4 (${v.shots} shots), thumbnail.jpg`);
  }

  // 5. Upload kit: title, description with chapters + sources, files.
  if (want("kit") && existsSync(f("timeline.json"))) {
    const script = readJson<EpisodeScript>(f("script.json"));
    const timeline = readJson<TimelinePiece[]>(f("timeline.json"));
    const chapters = buildChapters(timeline, lineTimings(timeline, readJson<AudioChunk[]>(f("chunks.json"))), script);
    const files = ["episode.mp4", "episode.mp3", "thumbnail.jpg"].filter((n) => existsSync(f(n)));
    writeFileSync(
      f("upload-kit.md"),
      [
        `# Upload kit · ${date} · Day ${entry.day}`,
        "",
        "## Title",
        "",
        episodeTitle(script),
        "",
        "## Description",
        "",
        "```",
        episodeDescription(entry, script, chapters),
        "```",
        "",
        "## Files",
        "",
        ...files.map((n) => `- ${n}${config.bucket ? `: gs://${config.bucket}/drafts/${date}/${n}` : ""}`),
        "",
        "## Podclick → Buzzsprout (Success Agent Podcast feed)",
        "",
        "With DAILY_SHOW_PICKUP=true in Podclick's .env, Podclick picks this episode up from the bucket on its own and lines it up for the 6:00 a.m. release (buzzsprout.json has the title and description). By hand:",
        "",
        "1. Podclick → **Upload Episode** → episode.mp3 (Buzzsprout is audio only). Use the title and description above.",
        "2. Ship it / set the closing for 6:00 a.m. MT with **Podcast feed (Buzzsprout)** on.",
        `3. YouTube: ${config.youtube.refreshToken ? "the pipeline already posts episode.mp4, so turn YouTube OFF in Podclick to avoid a duplicate." : "the pipeline isn't connected to YouTube, so turn YouTube on in Podclick and give it episode.mp4."}`,
        "4. Thumbnail: thumbnail.jpg.",
      ].join("\n"),
    );
    // What Podclick's daily-show pickup reads (services/daily_show_pickup.py).
    writeFileSync(
      f("buzzsprout.json"),
      JSON.stringify(
        { show: "Success Agent Daily", date, episode: entry.day, title: episodeTitle(script), description: episodeDescription(entry, script, chapters), audio: "episode.mp3", built_at: new Date().toISOString() },
        null,
        2,
      ),
    );
    console.log("→ upload-kit.md, buzzsprout.json");
  }

  // 6. Release: publish, or upload a draft for review.
  if (want("release")) {
    if (config.autoPublish) {
      // Podclick's Buzzsprout pickup reads the draft folder, so it goes up either way.
      if (config.bucket) await uploadDraft(date, dir);
      await publish(entry, date, dir);
    } else if (config.bucket) {
      console.log("→ draft upload (PODCLICK_AUTO_PUBLISH is off)");
      const urls = await uploadDraft(date, dir);
      console.log(`  draft ready for review:\n  ${urls.join("\n  ")}\n  approve with: --stage publish --date ${date}`);
    } else console.log(`→ no bucket configured; draft is in ${dir}`);
  }

  // 7. Publish an approved draft.
  if (stage === "publish") {
    if (!existsSync(f("script.json"))) {
      console.log("→ fetching draft from storage");
      await downloadDraft(date, dir);
    }
    await publish(entry, date, dir);
  }
}

async function publish(entry: CalendarEntry, date: string, dir: string) {
  console.log("→ publish");
  const f = (name: string) => path.join(dir, name);
  const script = readJson<EpisodeScript>(f("script.json"));
  const timeline = existsSync(f("timeline.json")) ? readJson<TimelinePiece[]>(f("timeline.json")) : [];
  const chunks = existsSync(f("chunks.json")) ? readJson<AudioChunk[]>(f("chunks.json")) : [];
  const chapters = timeline.length ? buildChapters(timeline, lineTimings(timeline, chunks), script) : [];
  const published: Record<string, unknown> = { publishedAt: new Date().toISOString() };

  if (existsSync(f("episode.mp4")) && youtubeConfigured()) {
    const yt = await uploadToYouTube({
      videoFile: f("episode.mp4"),
      thumbnail: existsSync(f("thumbnail.jpg")) ? f("thumbnail.jpg") : null,
      title: episodeTitle(script),
      description: episodeDescription(entry, script, chapters),
      tags: ["real estate", "real estate news", "AI in real estate", "mortgage rates", "Federal Reserve", "NAR", "realtor", "real estate agent"],
    });
    published.youtubeUrl = yt.url;
    console.log(`  YouTube: ${yt.url}`);
  } else if (existsSync(f("episode.mp4"))) {
    console.log("  YouTube not configured (YOUTUBE_CLIENT_ID / _SECRET / _REFRESH_TOKEN): skipped");
  }

  if (config.ownRssFeed) {
    const audioFile = f("episode.mp3");
    const ep = await publishEpisode({
      date,
      day: entry.day,
      title: episodeTitle(script),
      description: script.description,
      showNotesMarkdown: script.show_notes_markdown,
      audioFile,
      transcriptFile: f("transcript.txt"),
      durationSeconds: probeSeconds(audioFile),
    });
    published.rssAudioUrl = ep.audioUrl;
    console.log(`  own RSS feed: ${ep.audioUrl}`);
  }

  updateMeta(dir, published);
  console.log("  Podcast feed: Podclick ships episode.mp3 to Buzzsprout (automatic with DAILY_SHOW_PICKUP=true; steps in upload-kit.md).");
}

main().catch((err) => {
  console.error(err instanceof Error ? err.message : err);
  process.exit(1);
});
