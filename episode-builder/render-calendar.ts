/**
 * Writes episode-builder/docs/90-DAY-CALENDAR.md from calendar.ts.
 *   bun run render-calendar.ts
 */
import { writeFileSync } from "node:fs";
import path from "node:path";
import { BENCH, CALENDAR, SLOT_LABELS, validateCalendar, weekdayOf } from "./calendar";
import { PODCLICK_DIR, REPO_ROOT } from "./config";

const problems = validateCalendar();
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}

const short = (d: string) => new Date(`${d}T12:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
const cell = (s: string) => s.replace(/\|/g, "\\|");
const first = CALENDAR[0];
const last = CALENDAR[CALENDAR.length - 1];

const lines: string[] = [
  "# Success Agent Daily: 90-Day Episode Calendar",
  "",
  "> Generated from `episode-builder/calendar.ts`. Edit that file, then run",
  "> `bun run render-calendar.ts`. The daily automation reads",
  "> the same data, so this page and the pipeline never drift apart. The same",
  "> schedule is loaded into Podclick's Content Board (`shows/success_agent_daily.json`",
  "> in the PodclickAI repo, made by `bun run export-schedule.ts`).",
  "",
  `**Run:** ${weekdayOf(first.date)} ${short(first.date)}, 2026 → ${weekdayOf(last.date)} ${short(last.date)}, 2027 · ${CALENDAR.length} episodes, Monday to Friday · 28–34 min each. Weekends are JP's interview episodes.`,
  "",
  "Every episode: theme sting → hook → **The Headlines** (rates desk, housing data, industry, AI news) → **The Main Event** (below) → **Do This Today** → sign-off.",
  "",
  "Dates marked *(verify)* come from secondary sources or partial release schedules; the research step re-checks them the morning of the episode. Data releases are covered the morning **after** they land, because the show publishes before 8:30 a.m. ET.",
  "",
];

let week = 0;
let weekKey = "";
for (const e of CALENDAR) {
  // Week = the Monday on or before the episode date.
  const d = new Date(`${e.date}T12:00:00Z`);
  const monday = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 86_400_000).toISOString().slice(0, 10);
  if (monday !== weekKey) {
    if (weekKey) lines.push("");
    weekKey = monday;
    week += 1;
    const friday = new Date(new Date(`${monday}T12:00:00Z`).getTime() + 4 * 86_400_000).toISOString().slice(0, 10);
    lines.push(`## Week ${week} · ${short(monday)} – ${short(friday)}`, "");
    lines.push("| Ep | Date | Slot | Main Event | Do This Today |", "|---|---|---|---|---|");
  }
  const slot = SLOT_LABELS[e.slot] + (e.evergreen ? " 🎄 *(pre-produce)*" : "");
  const anchors = e.anchors?.length ? `<br>📅 ${e.anchors.join("; ")}` : "";
  lines.push(`| ${e.day} | ${weekdayOf(e.date).slice(0, 3)} ${short(e.date)} | ${slot} | **${cell(e.title)}**<br>${cell(e.main)}${cell(anchors)} | ${cell(e.doThisToday)} |`);
}

lines.push(
  "",
  "## Bench: backup topics",
  "",
  "The old weekend slots (AI Tool Lab build-alongs and Big Picture essays), unscheduled. When a planned weekday topic goes stale, swap one of these in by editing its entry in `calendar.ts`.",
  "",
  "| Slot | Topic | Do This Today |",
  "|---|---|---|",
  ...BENCH.map((b) => `| ${SLOT_LABELS[b.slot]} | **${cell(b.title)}**<br>${cell(b.main)} | ${cell(b.doThisToday)} |`),
  "",
);

const out = path.join(PODCLICK_DIR, "docs/90-DAY-CALENDAR.md");
writeFileSync(out, lines.join("\n"));
console.log(`wrote ${path.relative(REPO_ROOT, out)} (${CALENDAR.length} episodes, ${BENCH.length} on the bench)`);
