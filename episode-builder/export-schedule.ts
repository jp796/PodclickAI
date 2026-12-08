/**
 * Export the weekday schedule as JSON for Podclick's Content Board.
 *
 *   cd episode-builder && bun run export-schedule.ts      # writes ../shows/success_agent_daily.json
 *
 * Podclick loads that file with "Line up show" on /calendar (or
 * POST /api/calendar/import-show-schedule) and creates one draft podcast post
 * per episode. calendar.ts stays the source of truth: edit it, re-export,
 * re-import. The import only adds missing episodes, so it is safe to repeat.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { BENCH, CALENDAR, SLOT_LABELS, validateCalendar, weekdayOf } from "./calendar";
import { REPO_ROOT } from "./config";

const out = process.argv[2] || path.join(REPO_ROOT, "shows", "success_agent_daily.json");
const problems = validateCalendar();
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}

const schedule = {
  show: "Success Agent Daily",
  slug: "success-agent-daily",
  feed: "Success Agent Podcast W/ JP Fluellen",
  cadence: "Monday to Friday. Weekends are interview episodes.",
  length_min: 30,
  publish_time: "06:00",
  timezone: "America/Denver",
  source: "episode-builder/calendar.ts",
  episodes: CALENDAR.map((e) => ({
    episode: e.day,
    date: e.date,
    weekday: weekdayOf(e.date),
    segment: SLOT_LABELS[e.slot],
    title: e.title,
    main_event: e.main,
    headlines: e.headlines ?? [],
    do_this_today: e.doThisToday,
    anchors: e.anchors ?? [],
    evergreen: Boolean(e.evergreen),
  })),
  bench: BENCH.map((b) => ({ segment: SLOT_LABELS[b.slot], title: b.title, main_event: b.main, do_this_today: b.doThisToday })),
};

mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
writeFileSync(out, `${JSON.stringify(schedule, null, 2)}\n`);
console.log(`wrote ${out}: ${schedule.episodes.length} episodes (${schedule.episodes[0].date} → ${schedule.episodes.at(-1)?.date}), ${schedule.bench.length} bench topics`);
