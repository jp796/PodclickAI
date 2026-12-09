/**
 * Step 1: research. Claude with server-side web search + fetch gathers the
 * last ~36 hours of news for the standing beats plus the day's calendar topic
 * and returns a dated, sourced research brief (markdown). The script writer
 * may only use facts that appear in this brief.
 */
import type Anthropic from "@anthropic-ai/sdk";
import { type CalendarEntry, SLOT_LABELS, weekdayOf } from "./calendar";
import { runClaude, type ClaudeUsage } from "./claude";

const RESEARCH_SYSTEM = `You are the research producer for Podclick, a daily ~30-minute tactical podcast that turns real estate news and AI into practical business decisions for US agents, team leads, transaction coordinators and investor-agents.

Your job is to produce a factual research brief the script writer will rely on. Rules:
- Search the web. Prefer primary sources: federalreserve.gov, bls.gov, treasury.gov, freddiemac.com, nar.realtor, census.gov, company newsrooms, court filings. Then reputable press (Reuters, AP, CNBC, WSJ, Bloomberg, HousingWire, Inman, Realtor.com, The Real Deal, TechCrunch, The Verge).
- Every fact gets a source URL and the date it was published or the date the number applies to.
- Never estimate or fill a gap. If you cannot confirm something, put it under "Unconfirmed" and say why.
- Prefer news from the last 36 hours for the headlines; older material is fine for the deep dive background if dated.
- If sources disagree, give both numbers and which source said which.
- Prioritize facts that change an agent decision: winning listings, lead conversion, pricing, negotiation, client service, risk, or operating costs. Gather concrete workflow examples and limitations. Do not invent business results or ROI.
- No opinions in the brief. The writer adds the analysis.`;

const STANDING_BEATS = [
  "RATES DESK: current federal funds target range and the date/outcome of the most recent FOMC decision; the next FOMC date; market pricing for it (CME FedWatch or a report citing it); latest 10-year Treasury yield close and its 1-week change; latest Freddie Mac PMMS 30-year and 15-year averages (with survey date); any MBA weekly application data from this week.",
  "HOUSING DATA: any housing data released in the last 48 hours (NAR existing-home or pending sales, Census new-home sales or starts, Case-Shiller/FHFA, Realtor.com or Redfin/Zillow inventory reports), with the key figures.",
  "INDUSTRY: the top 2–4 real estate industry stories of the last 36 hours from NAR's newsroom, Inman, HousingWire, Real Estate News or The Real Deal (policy, lawsuits, MLS rules, brokerages, portals).",
  "AI NEWS: recent AI changes with a direct application to agent work (follow-up, listing preparation, client communication, research, or operations). Explain the verified capability, cost if available, limitations, and task it can help. Skip unrelated model races, chip news, and launch hype; say when there is no relevant update.",
  "AI IN REAL ESTATE: 1–2 recent stories on how agents, teams, brokerages or proptech companies are using AI (Inman AI coverage, surveys, product launches).",
];

export function buildResearchPrompt(entry: CalendarEntry, date: string): string {
  return [
    `Episode date: ${weekdayOf(date)}, ${date} (episode ${entry.day} of the weekday run). The episode publishes early morning US Mountain time.`,
    `Today's slot: ${SLOT_LABELS[entry.slot]}${entry.evergreen ? " (evergreen holiday episode: keep the headlines light)" : ""}.`,
    `Main Event topic: ${entry.title}`,
    `Main Event brief: ${entry.main}`,
    entry.anchors?.length ? `Dated anchors to confirm (anything marked "(verify)" is unconfirmed; check the real date and result): ${entry.anchors.join("; ")}` : "",
    entry.headlines?.length ? `Extra headline checks for today: ${entry.headlines.join("; ")}` : "",
    `Do This Today segment: ${entry.doThisToday}`,
    "",
    "Research these standing beats:",
    ...STANDING_BEATS.map((b) => `- ${b}`),
    "",
    "Then research the Main Event as an agent playbook: what changed, the business decisions affected, verified workflow examples, and practical constraints. Collect enough distinct material for worked examples and client conversations, rather than a long background lecture. Recheck assumptions and numbers from the calendar; current verified reporting takes precedence.",
    "",
    "Return the brief in this markdown layout:",
    "# Research brief — <date>",
    "## Rates desk",
    "## Housing data",
    "## Industry",
    "## AI news",
    "## AI in real estate",
    "## Main Event research",
    "## Do This Today notes",
    "## Unconfirmed / conflicting",
    "## Sources (numbered list: title — publisher — date — URL)",
    "",
    "Under each heading use bullets: the fact, then (source #n, date).",
  ]
    .filter(Boolean)
    .join("\n");
}

const RESEARCH_TOOLS: Anthropic.ToolUnion[] = [
  { type: "web_search_20260209", name: "web_search", max_uses: 25, user_location: { type: "approximate", country: "US" } },
  { type: "web_fetch_20260209", name: "web_fetch", max_uses: 12 },
];

export async function research(entry: CalendarEntry, date: string): Promise<{ brief: string; usage: ClaudeUsage }> {
  const result = await runClaude({
    system: RESEARCH_SYSTEM,
    prompt: buildResearchPrompt(entry, date),
    tools: RESEARCH_TOOLS,
    effort: "high",
    maxTokens: 48000,
  });
  if (!result.text.trim()) throw new Error("Research step returned an empty brief");
  return { brief: result.text.trim(), usage: result.usage };
}
