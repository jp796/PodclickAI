/**
 * Step 2: script. Claude turns the research brief + show bible + calendar
 * entry into a structured, word-counted episode script (JSON). A script
 * outside the word budget gets one revision pass.
 */
import { readFileSync } from "node:fs";
import type Anthropic from "@anthropic-ai/sdk";
import { type CalendarEntry, CALENDAR, SLOT_LABELS, weekdayOf } from "./calendar";
import { runClaude, type ClaudeUsage } from "./claude";
import { config } from "./config";

export const SEGMENT_IDS = ["cold_open", "headlines", "main_event", "do_this_today", "sign_off"] as const;
export type SegmentId = (typeof SEGMENT_IDS)[number];
export type Speaker = "HOST" | "ANALYST";

export interface ScriptLine {
  speaker: Speaker;
  text: string;
  /** Index into `sources` of the article on screen while this line is spoken; -1 = host on camera. */
  source_ref: number;
  /** Short on-screen caption (≤ 60 chars), e.g. "30-yr fixed: 7.21% (Freddie Mac)". Empty = keep the previous one. */
  lower_third: string;
  /** First line of a new story or topic inside a segment: a short transition sound plays before it. */
  topic_start?: boolean;
}
export interface ScriptSegment {
  id: SegmentId;
  lines: ScriptLine[];
}
export interface EpisodeScript {
  title: string;
  description: string;
  segments: ScriptSegment[];
  show_notes_markdown: string;
  sources: { title: string; url: string }[];
}

const SCRIPT_SCHEMA: Anthropic.JSONOutputFormat = {
  type: "json_schema",
  schema: {
    type: "object",
    additionalProperties: false,
    required: ["title", "description", "segments", "show_notes_markdown", "sources"],
    properties: {
      title: { type: "string" },
      description: { type: "string" },
      segments: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          required: ["id", "lines"],
          properties: {
            id: { type: "string", enum: [...SEGMENT_IDS] },
            lines: {
              type: "array",
              items: {
                type: "object",
                additionalProperties: false,
                required: ["speaker", "text", "source_ref", "lower_third", "topic_start"],
                properties: {
                  speaker: { type: "string", enum: ["HOST", "ANALYST"] },
                  text: { type: "string" },
                  source_ref: { type: "integer" },
                  lower_third: { type: "string" },
                  topic_start: { type: "boolean" },
                },
              },
            },
          },
        },
      },
      show_notes_markdown: { type: "string" },
      sources: {
        type: "array",
        items: {
          type: "object",
          additionalProperties: false,
          required: ["title", "url"],
          properties: { title: { type: "string" }, url: { type: "string" } },
        },
      },
    },
  },
};

function writerSystem(): string {
  const bible = readFileSync(config.showBiblePath, "utf8");
  const twoVoice = Boolean(config.analystVoiceId);
  return [
    `You write the full spoken script for ${config.show.onAirName}, the daily episode of the ${config.show.title}, read by the host ${config.hostName} with an AI voice. Follow the show bible exactly.`,
    "",
    bible,
    "",
    "The intro:",
    `- The pipeline puts this intro line at the top of the cold open, word for word: "${config.show.introLine}"`,
    "- So never write a welcome, a show introduction or the show's name in the cold open. Your cold open is only the hook: 20–40 words on today's biggest story and what an agent can do about it.",
    "",
    "Writing for the voice engine:",
    "- Write every word exactly as it should be spoken. Spell out symbols: 'percent', 'basis points', 'dollars'. Write '7.21%' as 'seven point two one percent'. Write years as spoken ('twenty twenty-seven').",
    "- No markdown, bullet points, stage directions or URLs inside spoken lines.",
    "- Keep each line to a short paragraph (1–3 sentences). Lead with the takeaway, use plain words, and cut repeated explanations.",
    twoVoice
      ? "- Two voices are available: HOST (all segments) and ANALYST (a second voice for the rates desk and data deep dives only; keep ANALYST under 20% of words)."
      : "- One voice only: every line's speaker is HOST.",
    "",
    "Video (the episode is also published as a video):",
    "- `sources` is the list of articles and releases you relied on, most important first. A line's `source_ref` is the 0-based index of the source shown full-screen while that line is spoken; use -1 when the host should be on camera (cold open hook, opinions, transitions, Do This Today steps, sign-off).",
    "- In the headlines, every story's lines point at that story's source. In the main event, show a source whenever a specific number, quote or report is being discussed; return to -1 for analysis.",
    "- `lower_third` is a short caption (≤ 60 characters) for the line, like \"Fed hikes to 4.00–4.25%\" or \"Do This Today: re-run payments\". Leave it empty to keep the previous caption.",
    "- `topic_start` is true on the first line of each new story inside a segment (every headline story after the first, and each new part of the Main Event), false otherwise. A short transition sound plays there, so mark real topic switches only: about 5–9 per episode. Segment starts get their own transition; don't mark them.",
    config.audioTags
      ? "- You may use ElevenLabs audio tags sparingly (at most one per paragraph), e.g. [pause], [chuckles], [serious]. Never use tags in the cold open."
      : "- Do not use bracketed audio tags.",
  ].join("\n");
}

function writerPrompt(entry: CalendarEntry, date: string, brief: string): string {
  const next = CALENDAR.find((e) => e.day === entry.day + 1);
  const nextLabel = next && weekdayOf(next.date) === "Monday" ? "Monday's episode" : "Tomorrow's episode";
  return [
    `Episode: ${weekdayOf(date)}, ${date}. Episode ${entry.day} of ${CALENDAR.length} (weekdays only; the weekend feed carries JP's interview episodes).`,
    `Slot: ${SLOT_LABELS[entry.slot]}.`,
    `Main Event: ${entry.title}`,
    `Main Event brief: ${entry.main}`,
    `Do This Today: ${entry.doThisToday}`,
    next ? `${nextLabel} (tease it in the sign-off): ${next.title}` : "This is the last episode of the 90-day run; tease 'the next 90 days'.",
    "",
    `Word budget: ${config.minWords}–${config.maxWords} spoken words total, split per the show bible's segment table. Count carefully.`,
    "Treat the calendar as a topic plan, not a required lecture. Build the Main Event around agent decisions, worked examples, and useful client language. Put long prompts and technical steps in the show notes.",
    "Use only facts from the research brief below. Anything under 'Unconfirmed' must be said as unconfirmed or left out.",
    "show_notes_markdown: a chapter list (segment names) and a 'Sources' list with every URL you relied on.",
    "",
    "<research_brief>",
    brief,
    "</research_brief>",
  ]
    .filter(Boolean)
    .join("\n");
}

export function countWords(script: EpisodeScript): number {
  return script.segments
    .flatMap((s) => s.lines)
    .reduce((n, l) => n + l.text.split(/\s+/).filter(Boolean).length, 0);
}

export function validateScript(script: EpisodeScript): string[] {
  const problems: string[] = [];
  const ids = script.segments.map((s) => s.id);
  if (ids.join(",") !== SEGMENT_IDS.join(",")) problems.push(`segments must be exactly ${SEGMENT_IDS.join(", ")} in order; got ${ids.join(", ")}`);
  if (!config.analystVoiceId && script.segments.some((s) => s.lines.some((l) => l.speaker !== "HOST"))) {
    problems.push("single-voice mode: every speaker must be HOST");
  }
  if (script.segments.some((s) => s.lines.some((l) => /https?:\/\//.test(l.text)))) problems.push("spoken lines must not contain URLs");
  const badRefs = script.segments.flatMap((s) => s.lines).filter((l) => l.source_ref < -1 || l.source_ref >= script.sources.length).length;
  if (badRefs) problems.push(`${badRefs} line(s) have a source_ref outside -1..${script.sources.length - 1}`);
  const words = countWords(script);
  if (words < config.minWords || words > config.maxWords) {
    problems.push(`spoken word count is ${words}; it must be between ${config.minWords} and ${config.maxWords}`);
  }
  return problems;
}

function parseScript(text: string): EpisodeScript {
  return JSON.parse(text) as EpisodeScript;
}

export async function writeScript(
  entry: CalendarEntry,
  date: string,
  brief: string,
): Promise<{ script: EpisodeScript; usage: ClaudeUsage; problems: string[] }> {
  const system = writerSystem();
  const usage: ClaudeUsage = { inputTokens: 0, outputTokens: 0, webSearches: 0 };
  const add = (u: ClaudeUsage) => {
    usage.inputTokens += u.inputTokens;
    usage.outputTokens += u.outputTokens;
  };

  const first = await runClaude({ system, prompt: writerPrompt(entry, date, brief), effort: "high", format: SCRIPT_SCHEMA });
  add(first.usage);
  let script = parseScript(first.text);
  let problems = validateScript(script);

  if (problems.length) {
    const revision = await runClaude({
      system,
      prompt: [
        writerPrompt(entry, date, brief),
        "",
        "Here is your previous draft. Revise it to fix every problem listed, keeping what works:",
        problems.map((p) => `- ${p}`).join("\n"),
        "",
        "<previous_draft>",
        first.text,
        "</previous_draft>",
      ].join("\n"),
      effort: "high",
      format: SCRIPT_SCHEMA,
    });
    add(revision.usage);
    script = parseScript(revision.text);
    problems = validateScript(script);
  }

  return { script: withIntroLine(script), usage, problems };
}

/** Put the fixed intro line first in the cold open (once; safe to call again). */
export function withIntroLine(script: EpisodeScript): EpisodeScript {
  const intro = config.show.introLine.trim();
  const cold = script.segments.find((s) => s.id === "cold_open");
  if (!intro || !cold || cold.lines[0]?.text.trim() === intro) return script;
  cold.lines.unshift({ speaker: "HOST", text: intro, source_ref: -1, lower_third: "", topic_start: false });
  return script;
}

/** Plain-text transcript for review, show notes and accessibility. */
export function scriptToTranscript(script: EpisodeScript): string {
  const label: Record<SegmentId, string> = {
    cold_open: "COLD OPEN",
    headlines: "THE HEADLINES",
    main_event: "THE MAIN EVENT",
    do_this_today: "DO THIS TODAY",
    sign_off: "SIGN-OFF",
  };
  return [
    script.title,
    "",
    ...script.segments.flatMap((s) => [`## ${label[s.id]}`, "", ...s.lines.map((l) => `${l.speaker}: ${l.text}`), ""]),
  ].join("\n");
}
