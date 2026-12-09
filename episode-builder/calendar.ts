/**
 * Success Agent Daily, 90-day editorial calendar: Mon 2026-12-14 → Fri 2027-03-12.
 * Monday to Friday only (65 episodes); weekends carry JP's interview episodes.
 *
 * The daily pipeline picks the entry for the episode date, researches the
 * last ~36 hours of news around it, then writes the script. Anchored dates
 * marked "(verify)" came from secondary sources or a partial release
 * schedule; the research step re-checks them every morning.
 *
 * Data releases are covered the MORNING AFTER they land: the show publishes
 * before 8:30 a.m. Eastern, which is when BLS (CPI, jobs) releases come out.
 *
 * Render the human-readable calendar with:
 *   bun run render-calendar.ts
 */

export type Slot =
  | "week-ahead"
  | "top-producer"
  | "team-ops"
  | "mistakes"
  | "industry"
  | "tool-lab"
  | "big-picture"
  | "data"
  | "special";

export interface CalendarEntry {
  day: number;
  /** YYYY-MM-DD, the episode's publish date. */
  date: string;
  slot: Slot;
  title: string;
  /** The Main Event brief: angle, questions to answer, what to bring back. */
  main: string;
  /** Headline beats to check besides the standing ones (rates, housing, industry, AI). */
  headlines?: string[];
  /** The "Do This Today" segment. */
  doThisToday: string;
  /** Dated events this episode depends on. "(verify)" = confirm the date first. */
  anchors?: string[];
  /** Holiday episode: produce ahead with `--date`; headlines stay light. */
  evergreen?: boolean;
}

export const SLOT_LABELS: Record<Slot, string> = {
  "week-ahead": "Week Ahead + Rate Desk",
  "top-producer": "Top Producer AI Playbook",
  "team-ops": "Team & Brokerage AI Ops",
  mistakes: "AI Mistakes Clinic",
  industry: "Industry Friday",
  "tool-lab": "AI Tool Lab",
  "big-picture": "Big Picture",
  data: "Data Day",
  special: "Holiday Special",
};

export const CALENDAR_START = "2026-12-14";

/**
 * Every planned topic in date order. Weekend dates are kept so the old weekend
 * topics survive as the bench; only weekdays become episodes.
 */
const ENTRIES: Omit<CalendarEntry, "day">[] = [
  // ── Week 1 ────────────────────────────────────────────────────────────────
  {
    date: "2026-12-14", slot: "data",
    title: "Launch: The Fed's December move and a 5% ten-year",
    main: "Break down last week's FOMC decision (Dec 9) and November CPI (Dec 10): the new funds-rate range, the dot plot for 2027, what the chair said, and why the 10-year near 5% keeps the 30-year fixed above 7%. Translate into buyer payment math on a $400K home, what it means for Q1 listings, and why investors should re-run every flip and rental underwriting at today's rates.",
    headlines: ["FOMC statement and dot plot", "November CPI", "Freddie Mac PMMS last Thursday", "Inman/Lofty AI usage index"],
    doThisToday: "Re-run your three hottest buyer leads' payment at today's rate and send each a 3-sentence text with their real number. Give the exact prompt to turn a rate sheet into a plain-English payment text.",
    anchors: ["2026-12-09 FOMC decision", "2026-12-10 November CPI (BLS)"],
  },
  {
    date: "2026-12-15", slot: "top-producer",
    title: "The 20-deal agent's daily AI stack",
    main: "Walk through an hour-by-hour day of an agent doing 20+ deals with AI: morning inbox and calendar triage, lead response, follow-up drafting, listing prep, end-of-day CRM notes. Contrast 'chat tool' users with 'workflow' users (Inman's two types of Realtors). Inman/Lofty survey: only 14% pay for a real-estate-specific AI tool, and most of them also pay for a general assistant. What that says about where value is.",
    doThisToday: "Pick ONE repeating task you did three times last week and write it down as a 5-step workflow before you touch any tool. Keep it: we score it on the Mar 12 finale.",
  },
  {
    date: "2026-12-16", slot: "team-ops",
    title: "Small teams are out-using big brokerages on AI",
    main: "Lofty's AI Index (via Inman, first edition covering October): 74% of independent small teams had AI do work for them vs 55% at large brokerages. Why small teams move faster (fewer approvals, owner-operators), where big brokerages win (data, compliance, scale), and what a team lead should copy. Note the sponsor relationship (Lofty is Inman's AI partner).",
    headlines: ["Any new Lofty AI Index edition (verify)"],
    doThisToday: "Ask each person on your team one question: 'What did AI do for you in the last two weeks?' Write the answers down. That's your baseline.",
  },
  {
    date: "2026-12-17", slot: "mistakes",
    title: "Mistake #1: pasting client data and wire info into chatbots",
    main: "Why agents paste contracts, IDs, bank letters and wire instructions into consumer chatbots; what the terms of service actually say about training and retention; the Inman report that the bigger risk from AI deal bots is sensitive client and wire data; how wire-fraud crews use AI voice and email. The fix: enterprise or team plans with data controls, redaction habits, and a never-list.",
    headlines: ["Freddie Mac PMMS (Thursday)", "This week's AI security news: the cryptography-vulnerability disclosures (Dec 5–6)"],
    doThisToday: "Write your 'never paste' list (SSNs, DOBs, bank and wire details, full contracts with signatures) and pin it next to your screen. Turn off chat-history training in every AI tool you use.",
  },
  {
    date: "2026-12-18", slot: "industry",
    title: "NAR's November sales and the lowest-volume year since 2010",
    main: "NAR's November existing-home sales (released this week; verify the exact date) against October's 3.75M annual rate, the lowest since August 2010, with the median at $416,700 and 5.1 months of supply. What 5+ months of inventory means for negotiation leverage, price cuts and concessions. Then the week's industry news from Inman and NAR's newsroom.",
    headlines: ["NAR November existing-home sales (verify date)", "Week's biggest AI story"],
    doThisToday: "Pull your MLS's months-of-supply for your top two price bands and put it in your next listing appointment as one sentence.",
    anchors: ["NAR November existing-home sales, mid-December (verify)"],
  },
  {
    date: "2026-12-19", slot: "tool-lab",
    title: "Build a brand-voice listing writer with a fact-check gate",
    main: "Step by step: build a custom assistant (Claude Project or custom GPT) loaded with your 10 best listing descriptions, your brokerage's advertising rules and a fair-housing checklist. The key move: a second pass that lists every factual claim (beds, baths, square footage, upgrades, schools) and marks each as 'verified from MLS/seller' or 'remove.'",
    doThisToday: "Homework: run your current active listing through the fact-check pass and fix anything it can't verify.",
  },
  {
    date: "2026-12-20", slot: "big-picture",
    title: "2026: the year AI went agentic",
    main: "What changed in 2026: from chat to agents that act inside your email, CRM and files; voice models that sound human; AI search answering 'who's the best agent in…'. What didn't change: trust, local knowledge, negotiation. Cover the year's biggest model launches and the December safety and security headlines. What this means for an agent's job description in 2027.",
    doThisToday: "Write down the three tasks you'd hand an AI assistant tomorrow if it worked perfectly. Keep the list and score it in 90 days.",
  },

  // ── Week 2 ────────────────────────────────────────────────────────────────
  {
    date: "2026-12-21", slot: "week-ahead",
    title: "Holiday-week market: rates over 7%, inventory at 5 months",
    main: "The year-end setup: rates, inventory, what buyers who are still shopping in late December look like (motivated, relocating, investors), and how to use the slow week. Week calendar: holiday-shortened data week; Freddie Mac moves to Wednesday if Thursday is a holiday (verify).",
    doThisToday: "Block two hours this week for the 'year-end database sweep' we cover tomorrow.",
  },
  {
    date: "2026-12-22", slot: "top-producer",
    title: "Database mining: AI re-engagement before January",
    main: "How top producers use AI to segment a messy CRM (past clients, sphere, stale leads), write a personal, non-generic note per segment, and find 'likely to move' signals (equity, life events, rate-lock duration). Guardrails: personal data stays in the CRM, opt-outs honored, no fake personalization.",
    doThisToday: "Export 50 past clients, tag each by segment, and send 10 handwritten-quality notes drafted with AI and edited by you.",
  },
  {
    date: "2026-12-23", slot: "team-ops",
    title: "Write your team's AI acceptable-use policy over the break",
    main: "A one-page AI policy for a team or small brokerage: approved tools and plans, the data never-list, human review before anything goes to a client, disclosure rules for AI images and voice, record-keeping, who owns prompts and templates. Read a sample policy on air.",
    doThisToday: "Copy the one-page template from the show notes and fill in your approved-tools list.",
  },
  {
    date: "2026-12-24", slot: "special", evergreen: true,
    title: "Christmas Eve special: the 12 AI mistakes of 2026",
    main: "A countdown of the 12 AI mistakes agents made most in 2026: tool sprawl, no human review, hallucinated property facts, fair-housing drift, PII in chatbots, AI cold calls without consent, undisclosed virtual staging, chatbots with no human handoff, AVM numbers as gospel, AI-drafted contract language, generic content, measuring vibes not hours. One fix each.",
    doThisToday: "Pick the one mistake on the list you've made, and fix it before New Year's.",
  },
  {
    date: "2026-12-25", slot: "special", evergreen: true,
    title: "Christmas Day: the AI tools worth paying for in 2027",
    main: "A practical gift guide: the categories worth paying for (a general assistant on a team plan, a meeting-notes tool, a CRM with real AI, a voice/video tool) and what to cancel. Use the Inman/Lofty survey data on what agents actually pay for. No affiliate hype; give price ranges only if the brief has them.",
    doThisToday: "Audit your AI subscriptions: list each, its monthly cost, and the last time it saved you an hour.",
  },
  {
    date: "2026-12-26", slot: "tool-lab",
    title: "Build your 2027 business plan with AI",
    main: "Turn a GCI goal into a daily activity plan with an AI assistant: average price, commission, conversion rates, appointments needed, contacts per day. Then stress-test it at today's rates and inventory. Build the prompt live and show the follow-up questions to ask the model.",
    doThisToday: "Homework: run your own numbers and write the one daily activity number you'll track.",
  },
  {
    date: "2026-12-27", slot: "big-picture",
    title: "AI search is the new portal",
    main: "Will buyers start their search in ChatGPT, Gemini or Perplexity in 2027? Portal apps inside chat assistants, AI answers to 'best agent in [city]', and Inman's report (citing Local Falcon) that 91.5% of top-producing agents never show up in AI search results. What 'answer engine optimization' means for an agent: reviews, consistent profiles, local content.",
    doThisToday: "Ask three AI assistants 'Who are the best real estate agents in [your city]?' and write down who shows up and why.",
  },

  // ── Week 3 ────────────────────────────────────────────────────────────────
  {
    date: "2026-12-28", slot: "week-ahead",
    title: "Last week of 2026: Case-Shiller and the Fed minutes",
    main: "Week ahead: S&P Cotality Case-Shiller (last Tuesday of the month, verify), FOMC minutes from the December meeting (Wednesday, 2 p.m. ET, three weeks after the meeting), Freddie Mac. What the minutes could reveal about how many hikes the committee sees in 2027, and how bond traders might react.",
    anchors: ["2026-12-29 Case-Shiller (verify)", "2026-12-30 FOMC minutes"],
    doThisToday: "Send your sphere a 4-sentence 'year in your market' note with three local numbers.",
  },
  {
    date: "2026-12-29", slot: "top-producer",
    title: "Speed-to-lead in 60 seconds",
    main: "Response time decides who gets the lead. How top producers use AI to answer every inquiry fast: instant SMS and email replies, AI voice callbacks, qualification questions, booking straight onto the calendar, and a hard human handoff. TCPA and consent basics for texting and AI-voice calls (FCC treats AI-generated voices as 'artificial' under TCPA). Measure: median response time, contact rate, appointments.",
    doThisToday: "Time your own response to your next three leads. Write down the number. That's the metric.",
  },
  {
    date: "2026-12-30", slot: "team-ops",
    title: "The team AI scorecard: measure hours, not hype",
    main: "Inman's 'stop debating AI, start measuring it' argument. A team scorecard: hours saved per agent per week, lead response time, follow-up completion, listing launch time, error rate. How to collect it in 10 minutes a week. Mention Case-Shiller (released yesterday) in headlines.",
    headlines: ["Case-Shiller (released yesterday, verify)", "FOMC minutes preview (2 p.m. ET today)"],
    doThisToday: "Set up a 5-question weekly form for your team: hours saved, best use, worst miss, one prompt to share, one tool to drop.",
  },
  {
    date: "2026-12-31", slot: "special", evergreen: true,
    title: "2026 Wrapped: the 10 stories that defined real estate and AI",
    main: "The year's ten defining stories: rates stuck above 7% late in the year and a Fed that turned to hiking; the lowest sales pace since 2010; the commission-settlement aftermath; Clear Cooperation and private listings; brokerage consolidation; AI going agentic; AI search; voice AI; AI security; regulation. One takeaway each.",
    doThisToday: "Write your own top three business lessons of 2026 in one paragraph.",
  },
  {
    date: "2027-01-01", slot: "special", evergreen: true,
    title: "2027 forecast: bull, base and bear",
    main: "Three scenarios for 2027 using the published forecasts available at production time (NAR, MBA, Fannie Mae, Realtor.com, Zillow; cite each one): rates, prices, sales volume, inventory. Then three AI predictions for the industry. Be explicit that these are forecasts and where they disagree.",
    doThisToday: "Pick the scenario you believe and write one business decision you'd make differently under each of the other two.",
  },
  {
    date: "2027-01-02", slot: "tool-lab",
    title: "Set up an AI chief of staff in 60 minutes",
    main: "Step by step: connect an AI assistant to email and calendar (with the right permissions), build a morning triage routine (needs-reply, FYI, deals), draft replies for review, and a daily 5-line brief. What to never let it send without you.",
    doThisToday: "Homework: run the morning triage on your inbox Monday and count how many emails you didn't have to read.",
  },
  {
    date: "2027-01-03", slot: "big-picture",
    title: "Regulation catches up: AI rules that touch agents",
    main: "The White House AI Task Force safety commitments (internal safety team + external auditor by Dec 31, 2026, per reports; verify), state AI laws (Colorado's AI Act and others), FCC rules on AI voice calls, FTC on fake reviews and AI claims, HUD and fair-housing exposure in ad targeting. What actually applies to an agent and what doesn't.",
    doThisToday: "Check your website, chatbot and ads for any AI-generated testimonials or reviews. Remove anything that isn't a real client's words.",
  },

  // ── Week 4 ────────────────────────────────────────────────────────────────
  {
    date: "2027-01-04", slot: "week-ahead",
    title: "First full week of 2027: minutes, jobs and CES",
    main: "Break down last week's FOMC minutes (Dec 30). Week ahead: December jobs report Friday (verify date), CES in Las Vegas (verify dates) and the smart-home/AI products agents will hear about from buyers, Freddie Mac Thursday. What a hot or cold jobs number does to the 10-year.",
    anchors: ["2026-12-30 FOMC minutes", "2027-01-08 December jobs report (verify)", "CES 2027, early January (verify)"],
    doThisToday: "Set a 7:00 a.m. Friday reminder to read the jobs headline and the 10-year's reaction before your first appointment.",
  },
  {
    date: "2027-01-05", slot: "top-producer",
    title: "Listing appointments with AI",
    main: "How top listing agents prep with AI: a CMA narrative a seller can follow, a net sheet at three prices, a 'what buyers will object to' list from the photos, and a pricing-strategy story at 5+ months of supply. The line: AI drafts, you price. Never present an AVM as your opinion of value.",
    doThisToday: "Before your next listing appointment, have AI write the three toughest questions the seller will ask, and practice your answers out loud.",
  },
  {
    date: "2027-01-06", slot: "team-ops",
    title: "Onboard a new agent in 30 days with an AI coach",
    main: "Use AI to build a 30-day onboarding track: role-play scripts (buyer consult, listing objection, price reduction call), quizzes on contracts and local rules, shadowing checklists. How a team lead reviews progress. Pair it with the '90-day AI training, one workflow a month' approach.",
    doThisToday: "Record your best buyer-consultation pitch on your phone, get a transcript, and turn it into a role-play script for your team.",
  },
  {
    date: "2027-01-07", slot: "mistakes",
    title: "Mistake: hallucinated listing facts",
    main: "AI invents square footage, upgrades, school assignments, views and HOA facts. Why it happens (models fill gaps), the liability trail (misrepresentation, MLS fines, Code of Ethics Article 12 on truthful advertising), and the fix: facts come only from MLS data and seller disclosures; AI only writes style.",
    headlines: ["Freddie Mac PMMS", "CES AI and smart-home headlines (verify dates)"],
    doThisToday: "Add this line to every listing prompt: 'Use only the facts below. If a fact is missing, leave it out. Do not infer.'",
  },
  {
    date: "2027-01-08", slot: "industry",
    title: "CES for agents + the week in industry news",
    main: "What from CES 2027 will show up in listings and buyer questions (smart home, energy, AI assistants in the home) and how to talk about it without overpromising. Then NAR, Inman and MLS news of the week. Jobs report is out at 8:30 a.m. ET this morning: preview only; full breakdown Monday.",
    anchors: ["2027-01-08 December jobs report 8:30 a.m. ET (verify)"],
    doThisToday: "Add a 'smart home & energy' line to your listing input sheet so sellers tell you what they have.",
  },
  {
    date: "2027-01-09", slot: "tool-lab",
    title: "A market-update video in 20 minutes",
    main: "Build-along: pull three local numbers, have AI write a 60-second script, record it yourself or with a cloned voice (with disclosure), add captions, cut vertical. Ethics: clone only your own voice, label AI-generated content, never fake a client testimonial.",
    doThisToday: "Homework: post one 60-second market update this weekend.",
  },
  {
    date: "2027-01-10", slot: "big-picture",
    title: "Voice AI everywhere",
    main: "Real-time voice models (Google's Gemini Live, ElevenLabs v4, OpenAI's voice products), AI phone agents for inbound calls, and AI voices in scams. What it means for client communication, for showings and lockbox access, and for wire-fraud verification (call-back on a known number, code words).",
    doThisToday: "Set up a verbal code word with your title company or closing attorney for any wire change.",
  },

  // ── Week 5 ────────────────────────────────────────────────────────────────
  {
    date: "2027-01-11", slot: "week-ahead",
    title: "Jobs, then NAR's year-end numbers and December CPI",
    main: "Break down Friday's December jobs report and the bond market's reaction. Week ahead: NAR's December and full-year 2026 existing-home sales (Tue Jan 12, verify), December CPI (Wed Jan 13, 8:30 a.m. ET), Freddie Mac Thursday. Set expectations for each.",
    anchors: ["2027-01-12 NAR existing-home sales (verify)", "2027-01-13 December CPI (BLS)"],
    doThisToday: "Write your one-sentence market call for Q1 and say it the same way to every client this week.",
  },
  {
    date: "2027-01-12", slot: "top-producer",
    title: "Your own pipeline forecast with AI",
    main: "How top producers use AI to forecast their own next 90 days: export pipeline and leads, score each by stage and age, estimate closings and GCI, flag stalled deals. NAR's year-end numbers come out at 10 a.m. ET today: preview in headlines.",
    doThisToday: "Export your pipeline and ask AI: 'Which five deals are most likely to stall, and what's the next step for each?'",
  },
  {
    date: "2027-01-13", slot: "data",
    title: "NAR's 2026 year-end: how bad, and what's next",
    main: "Yesterday's NAR release: December pace and full-year 2026 totals, median price, inventory, first-time buyer share, cash share. Compare with 2025 and with the 2010 low. What agents should say to sellers about 2027 pricing. Preview today's December CPI (8:30 a.m. ET).",
    headlines: ["December CPI preview (8:30 a.m. ET today)"],
    anchors: ["2027-01-12 NAR existing-home sales (verify)"],
    doThisToday: "Make one slide with three local year-end numbers next to the national ones for your listing presentation.",
  },
  {
    date: "2027-01-14", slot: "data",
    title: "December CPI: does inflation lock in more hikes?",
    main: "Yesterday's December CPI: headline, core, shelter. Why shelter inflation matters for rents and for the Fed. Market pricing for the Jan 26–27 FOMC. Mortgage-rate math. Mistakes Clinic moves to Do This Today.",
    headlines: ["Freddie Mac PMMS"],
    anchors: ["2027-01-13 December CPI"],
    doThisToday: "Mistake of the day: sending clients AI-written 'rates are about to drop' content. Delete any rate prediction you didn't make yourself.",
  },
  {
    date: "2027-01-15", slot: "industry",
    title: "Clear Cooperation, private listings and the lawsuit fight",
    main: "Where NAR's Clear Cooperation Policy stands, the private/office-exclusive listing debate, the Umansky/ThePLS lawsuit and NAR's subpoena of the American Real Estate Association, portal listing standards, and the commission-settlement aftermath (verify every status, date and dollar figure against court or NAR sources). What a listing agent must disclose to sellers about marketing choices.",
    headlines: ["New Lofty AI Index edition (verify)"],
    doThisToday: "Rewrite your seller marketing-options explanation in plain English and have AI check it for anything misleading.",
  },
  {
    date: "2027-01-16", slot: "tool-lab",
    title: "Build a fair-housing checker for every ad",
    main: "Build a prompt or assistant that reviews listing copy, social posts and ad targeting for steering language and protected-class references, explains each flag, and suggests a neutral rewrite. Test it on tricky examples ('perfect for young families,' 'walk to church,' school language). It flags; a human decides.",
    doThisToday: "Homework: run your last five posts through the checker.",
  },
  {
    date: "2027-01-17", slot: "big-picture",
    title: "Unlicensed AI bots closing deals",
    main: "Inman's November report that unlicensed AI agents are closing deals, mostly in rural markets. Is this the start of buyer-agent replacement or an edge case? Licensing law, liability, consumer protection, and where an agent's value is hardest to automate: local judgment, negotiation, problem-solving at inspection.",
    doThisToday: "Write the three moments in your last deal where a bot would have failed. Use them in your buyer consultation.",
  },

  // ── Week 6 ────────────────────────────────────────────────────────────────
  {
    date: "2027-01-18", slot: "week-ahead",
    title: "MLK week: pending sales and the run-up to Fed + Inman",
    main: "Week ahead: NAR December pending home sales (Tue Jan 19, verify), Freddie Mac, the run-up to next week's FOMC and Inman Connect New York. What the CPI print did to rate expectations.",
    anchors: ["2027-01-18 MLK Day (markets closed)", "2027-01-19 NAR pending home sales (verify)"],
    doThisToday: "Book three listing-prep conversations for spring sellers this week.",
  },
  {
    date: "2027-01-19", slot: "top-producer",
    title: "Negotiation prep with AI",
    main: "How top producers use AI to prep negotiations: role-play the other agent, list the other side's likely priorities, draft repair-request responses, model concessions at today's rates (rate buydown vs price cut). Guardrail: no confidential client info in public tools; AI never drafts contract language.",
    doThisToday: "Before your next negotiation, have AI play the other agent for five minutes.",
  },
  {
    date: "2027-01-20", slot: "team-ops",
    title: "ISAs vs AI voice agents: who answers the phone",
    main: "Teams are replacing or augmenting inside sales agents with AI voice. Cost, contact rate, conversion, consent and caller-disclosure rules, and the handoff design that keeps humans on qualified conversations. Hybrid models that work. Headline: yesterday's pending home sales.",
    headlines: ["NAR December pending home sales (released yesterday, verify)"],
    doThisToday: "Listen to five of your team's recorded lead calls and mark the moment each one was won or lost.",
  },
  {
    date: "2027-01-21", slot: "mistakes",
    title: "Mistake: AI cold calls and texts without consent",
    main: "The TCPA exposure: AI-generated voices count as 'artificial' voices under the FCC's 2024 ruling, consent requirements for autodialed and prerecorded calls and texts, Do Not Call, state mini-TCPA laws. Real-world settlement examples if the brief has them. The fix: consent capture, DNC scrubs, and a human on outbound.",
    headlines: ["Freddie Mac PMMS"],
    doThisToday: "Check your lead forms: does each one have clear consent language for calls and texts? Fix the ones that don't.",
  },
  {
    date: "2027-01-22", slot: "industry",
    title: "Inman Connect New York preview",
    main: "Inman Connect New York (Jan 26–28, New York Hilton Midtown): the AI sessions and themes to watch, who's speaking, and the questions we want answered. Plus the week's industry and AI news.",
    anchors: ["2027-01-26 to 01-28 Inman Connect New York"],
    doThisToday: "Write the one question you'd ask a brokerage CEO about AI. We'll look for the answer next week.",
  },
  {
    date: "2027-01-23", slot: "tool-lab",
    title: "The open-house follow-up machine",
    main: "Build-along: digital sign-in, an AI-drafted personal follow-up within an hour (based on what the visitor said), a 14-day nurture, and CRM notes. Consent and opt-out built in.",
    doThisToday: "Homework: use it at your next open house and count replies.",
  },
  {
    date: "2027-01-24", slot: "big-picture",
    title: "Who wins the AI layer of real estate?",
    main: "Portals, brokerages, CRMs, MLSs, Big Tech assistants or the individual agent: who owns the client relationship when AI does the searching and scheduling? Follow the data: listings, conversations, transactions.",
    doThisToday: "List the client data you own that no portal has. That's your moat.",
  },

  // ── Week 7 (Fed + Inman Connect) ──────────────────────────────────────────
  {
    date: "2027-01-25", slot: "week-ahead",
    title: "Fed week meets Inman Connect week",
    main: "Week ahead: FOMC Jan 26–27 (decision Wed 2 p.m. ET, press conference after), Inman Connect New York Jan 26–28, Case-Shiller Tuesday (verify). Market pricing for the decision and what each outcome does to the 10-year and mortgage rates.",
    anchors: ["2027-01-26 to 01-27 FOMC", "2027-01-26 Case-Shiller (verify)"],
    doThisToday: "Prepare two versions of your client rate text: one for a hike, one for a hold. Send the right one Thursday.",
  },
  {
    date: "2027-01-26", slot: "top-producer",
    title: "Content that doesn't sound like everyone else's AI",
    main: "Why AI content all sounds the same, and how top producers fix it: feed it your own voice (transcripts, past emails), local specifics only you know, opinions, and stories from real deals (with permission). Inman Connect Day 1 starts today: preview in headlines.",
    doThisToday: "Record a 3-minute voice memo about a local market opinion, transcribe it, and let AI shape it into a post without changing your words.",
  },
  {
    date: "2027-01-27", slot: "team-ops",
    title: "Inman Connect Day 1: what teams should take from it",
    main: "Recap of Inman Connect Day 1 AI themes, filtered for team leads and brokers: what's real, what's demo-ware, what to pilot. Fed decision is today at 2 p.m. ET: preview only.",
    headlines: ["Inman Connect Day 1 coverage", "FOMC decision today 2 p.m. ET (preview)", "Case-Shiller (yesterday, verify)"],
    doThisToday: "Pick one product you heard about this week and write the pilot test: who uses it, for how long, and what number decides if you keep it.",
  },
  {
    date: "2027-01-28", slot: "data",
    title: "Fed decision day after: what the Fed did and said",
    main: "Yesterday's FOMC decision, the statement changes, the vote, and the chair's press conference. Bond and mortgage-rate reaction. What it means for spring buyers and investors. Mistakes Clinic moves to Do This Today.",
    headlines: ["Freddie Mac PMMS", "Inman Connect Day 2 headlines"],
    anchors: ["2027-01-27 FOMC decision"],
    doThisToday: "Mistake of the day: letting AI write your rate commentary. Send your clients your own two sentences on what the Fed did.",
  },
  {
    date: "2027-01-29", slot: "industry",
    title: "Inman Connect New York: the full recap",
    main: "The three days of Inman Connect: the biggest announcements, the AI products, the policy and NAR conversations, what brokerage leaders said about agents and AI, and what it means for a working agent.",
    anchors: ["2027-01-28 Inman Connect final day"],
    doThisToday: "Watch one session replay or read one recap and write the single idea you'll use this quarter.",
  },
  {
    date: "2027-01-30", slot: "tool-lab",
    title: "AI bookkeeping before tax time",
    main: "Build-along: categorize a year of business expenses with AI, reconcile commission statements, prepare a CPA packet, track mileage. Privacy note: use tools with proper data controls; the CPA makes the calls. 1099 deadline context (Jan 31; verify for 2027).",
    doThisToday: "Homework: export last year's transactions and get them categorized before you see your CPA.",
  },
  {
    date: "2027-01-31", slot: "big-picture",
    title: "AI and housing affordability",
    main: "Can AI move affordability: faster underwriting, cheaper closings, better valuation models, construction tech? Where AI could raise costs (algorithmic rent pricing lawsuits). Honest about what's proven and what's pitch.",
    doThisToday: "Ask your lender partner what AI is changing in their underwriting this year, and share the answer with buyers.",
  },

  // ── Week 8 ────────────────────────────────────────────────────────────────
  {
    date: "2027-02-01", slot: "week-ahead",
    title: "February setup: jobs Friday, spring market prep",
    main: "Week ahead: January jobs report (Fri Feb 5, 8:30 a.m. ET), Freddie Mac, any Fed speeches after the January meeting. Spring listing season starts now: what inventory and rates say about pricing strategy.",
    anchors: ["2027-02-05 January jobs report (BLS)"],
    doThisToday: "List every spring seller conversation you've had and set a date for each one.",
  },
  {
    date: "2027-02-02", slot: "top-producer",
    title: "The investor-agent's AI underwriting stack",
    main: "How investor-agents use AI to underwrite flips and rentals: pull comps, pick the right ones, set ARV, size rehab from photos, run carry costs at today's rates, and get to maximum allowable offer. Where AI is wrong (condition, micro-location) and the human checks that matter.",
    doThisToday: "Underwrite one deal two ways, AI-first and by hand, and compare the ARV and MAO.",
  },
  {
    date: "2027-02-03", slot: "team-ops",
    title: "Transaction coordination with AI, contract to close",
    main: "How TCs and ops teams use AI: reading contracts into deadlines, building the closing timeline, drafting party emails, chasing documents, compliance checklists. Where errors happen (dates, contingencies, addenda) and the review step that catches them.",
    doThisToday: "Take your last closed file and list every date AI would need to get exactly right. That's your QA checklist.",
  },
  {
    date: "2027-02-04", slot: "mistakes",
    title: "Mistake: undisclosed AI photos and virtual staging",
    main: "Virtual staging, sky replacement, removed power lines, AI 'renovated' renderings: MLS rules on altered photos, required disclosures, buyer complaints and fines. The fix: label every altered image, keep the originals in the listing, never alter permanent features.",
    headlines: ["Freddie Mac PMMS"],
    doThisToday: "Check your active listings' photos and add 'virtually staged' labels wherever they're missing.",
  },
  {
    date: "2027-02-05", slot: "industry",
    title: "Brokerage consolidation and what it means for agents",
    main: "The consolidation wave (verify the current status of each deal in the brief), portal vs brokerage fights over listing access, and what agents should watch in their own splits, fees and tech stacks. Jobs report is out at 8:30 a.m. ET: preview only.",
    headlines: ["January jobs report preview"],
    doThisToday: "Write down what your brokerage's tech actually does for you and what you pay for it.",
  },
  {
    date: "2027-02-06", slot: "tool-lab",
    title: "A prompting masterclass for agents",
    main: "The five prompt moves that matter: give context (who, what, why), give examples, set the format, ask it to ask you questions first, and make it check its own work. Live examples: listing copy, a price-reduction email, a buyer-consult agenda.",
    doThisToday: "Homework: rewrite your most-used prompt with all five moves and compare results.",
  },
  {
    date: "2027-02-07", slot: "big-picture",
    title: "AI, security and wire fraud in 2027",
    main: "December's cryptography-vulnerability disclosures from OpenAI and Anthropic and the push to post-quantum standards, AI-written phishing, deepfake voices, and title-company fraud. Translate to the closing table: verification steps every agent should require.",
    doThisToday: "Add a wire-fraud warning to your first email to every new client, and say it out loud at the consultation.",
  },

  // ── Week 9 ────────────────────────────────────────────────────────────────
  {
    date: "2027-02-08", slot: "week-ahead",
    title: "Jobs breakdown, then NAR sales and January CPI",
    main: "Break down Friday's January jobs report. Week ahead: NAR January existing-home sales (Wed Feb 10, verify), January CPI (Thu Feb 11), PPI (Fri Feb 12), Freddie Mac. Where rates sit going into spring.",
    anchors: ["2027-02-10 NAR existing-home sales (verify)", "2027-02-11 January CPI (BLS)"],
    doThisToday: "Update your buyer payment chart at today's rate and send it to everyone pre-approved.",
  },
  {
    date: "2027-02-09", slot: "top-producer",
    title: "Building your own GPT with your scripts and brand",
    main: "How top producers build a personal assistant (custom GPT, Claude Project, Gemini Gem) loaded with their scripts, FAQs, market stats, brokerage rules and brand voice. What to put in, what to keep out, how to keep it current.",
    doThisToday: "Collect your 10 most-used scripts and emails into one document. That's the start of your assistant.",
  },
  {
    date: "2027-02-10", slot: "team-ops",
    title: "The marketing department of one",
    main: "How teams run content with AI: one weekly content plan, one long piece cut into ten, local data posts, video scripts, review requests. Approval workflow and brand standards. NAR's January sales are out at 10 a.m. ET today: preview.",
    doThisToday: "Plan next week's content in one 30-minute AI session and schedule it.",
  },
  {
    date: "2027-02-11", slot: "data",
    title: "January home sales: is spring starting early?",
    main: "Yesterday's NAR January existing-home sales: pace, median price, inventory, months of supply, days on market. Is the spring market starting early or late? January CPI is out at 8:30 a.m. ET today: preview.",
    headlines: ["Freddie Mac PMMS", "January CPI preview"],
    anchors: ["2027-02-10 NAR existing-home sales (verify)"],
    doThisToday: "Mistake of the day: using national numbers in a local conversation. Swap one national stat in your materials for a local one.",
  },
  {
    date: "2027-02-12", slot: "data",
    title: "January CPI and the March Fed meeting",
    main: "Yesterday's January CPI: headline, core, shelter. What it means for the March 16–17 FOMC and the 10-year. The week's industry and AI news in headlines.",
    anchors: ["2027-02-11 January CPI"],
    doThisToday: "Write a 3-sentence 'what inflation means for your payment' text for buyers.",
  },
  {
    date: "2027-02-13", slot: "tool-lab",
    title: "Meeting notes to CRM, automatically",
    main: "Build-along: record (with consent) a buyer consultation or listing appointment, get an AI summary with action items, push notes and tasks into the CRM, draft the follow-up email. Consent laws for recording (one-party vs all-party states).",
    doThisToday: "Homework: use it on your next client meeting and send the follow-up within an hour.",
  },
  {
    date: "2027-02-14", slot: "big-picture",
    title: "Love letters, AI and fair housing",
    main: "Valentine's Day episode: buyer 'love letters' to sellers, why many agents and brokerages refuse to pass them along (fair-housing risk), and the new twist: AI-written letters and AI-generated buyer photos and videos. What listing and buyer agents should do.",
    doThisToday: "Write your policy on buyer letters in one sentence and put it in your listing agreement conversation.",
  },

  // ── Week 10 ───────────────────────────────────────────────────────────────
  {
    date: "2027-02-15", slot: "week-ahead",
    title: "Presidents Day week: pending sales and Fed minutes",
    main: "Week ahead: NAR January pending home sales and the January FOMC minutes (both Wed Feb 17, verify), Freddie Mac Thursday. What the minutes could say about the pace of hikes.",
    anchors: ["2027-02-15 Presidents Day (markets closed)", "2027-02-17 NAR pending home sales (verify)", "2027-02-17 FOMC minutes (verify)"],
    doThisToday: "Call three past clients who bought in the last two years and ask how the house is working for them.",
  },
  {
    date: "2027-02-16", slot: "top-producer",
    title: "Expireds, FSBOs and AI: what's allowed",
    main: "How top producers use AI for expired and FSBO prospecting: research the listing history, write a specific (not generic) pitch, prepare a pricing story. Compliance: DNC, TCPA, state rules, no AI voice robocalls, honest claims.",
    doThisToday: "Pick one expired listing and have AI write a one-page 'why it didn't sell' analysis from the public listing history. Use it in your pitch.",
  },
  {
    date: "2027-02-17", slot: "team-ops",
    title: "Agentic AI inside brokerages",
    main: "Inman's survey on brokerage power users adopting agentic AI (tools that act across files and software). What agentic tools do in ops: file audits, compliance checks, document chasing, reporting. Permissions, audit trails and the human sign-off.",
    headlines: ["Pending home sales and FOMC minutes today (preview)"],
    doThisToday: "Pick one ops task that takes over an hour a week and write the rules an AI agent would need to do it.",
  },
  {
    date: "2027-02-18", slot: "data",
    title: "Pending sales and the Fed minutes: spring's first signals",
    main: "Yesterday's January pending home sales and FOMC minutes. Read pending sales as the leading indicator for March and April closings. What the minutes say about 2027 hikes. Mistake of the day in Do This Today.",
    headlines: ["Freddie Mac PMMS"],
    anchors: ["2027-02-17 NAR pending home sales (verify)", "2027-02-17 FOMC minutes (verify)"],
    doThisToday: "Mistake of the day: AI-summarized inspection reports. Always read the full report sections behind every 'major' item before advising a client.",
  },
  {
    date: "2027-02-19", slot: "industry",
    title: "NAR policy check-in: MLS rules, AI and the Code of Ethics",
    main: "What NAR, MLSs and state commissions are saying about AI: advertising rules (Code of Ethics Article 12), misrepresentation (Article 2), photo alteration rules, AI disclosures, license-law questions. Any new NAR guidance (verify in the brief). Plus the week's AI story.",
    doThisToday: "Read your MLS's rules on photos and remarks once this year. It takes 15 minutes.",
  },
  {
    date: "2027-02-20", slot: "tool-lab",
    title: "Your first no-code automation",
    main: "Build-along with a no-code automation tool: new lead → AI qualification summary → CRM task → text to you. Error handling, consent, and how to turn it off. Keep it to one automation that works.",
    doThisToday: "Homework: build it and run it on five test leads before going live.",
  },
  {
    date: "2027-02-21", slot: "big-picture",
    title: "The agent of 2030",
    main: "A thought piece: which parts of the job AI absorbs (search, scheduling, paperwork, first drafts), which grow in value (advice, negotiation, local judgment, trust), and how compensation might change. Use real data where the brief has it.",
    doThisToday: "Write down what clients will still pay you for in 2030. Lead with that in your marketing now.",
  },

  // ── Week 11 ───────────────────────────────────────────────────────────────
  {
    date: "2027-02-22", slot: "week-ahead",
    title: "Late February: Case-Shiller and spring pricing",
    main: "Week ahead: Case-Shiller (Tue Feb 23, verify), Freddie Mac, any Fed speeches ahead of March. Spring pricing strategy: where list-to-sale ratios and price cuts are trending.",
    anchors: ["2027-02-23 Case-Shiller (verify)"],
    doThisToday: "Pull price-reduction counts for your top price band. Use it to set expectations with every spring seller.",
  },
  {
    date: "2027-02-23", slot: "top-producer",
    title: "AI for open houses and showings",
    main: "How top producers use AI around showings: route planning, showing feedback summaries, buyer debriefs, quick comps on the spot, follow-up drafted in the car. Safety: share location with your office, verify unknown buyers.",
    doThisToday: "After your next showing, dictate a 60-second debrief and let AI turn it into the client follow-up.",
  },
  {
    date: "2027-02-24", slot: "team-ops",
    title: "Recruiting and retention with AI as a value prop",
    main: "Teams use their AI stack to recruit: less admin, faster leads, better marketing. What agents ask in interviews now, how to show (not tell), and the trap of promising tech that nobody uses.",
    headlines: ["Case-Shiller (yesterday, verify)"],
    doThisToday: "Record a 2-minute screen video of your team's best AI workflow. Use it in your next recruiting conversation.",
  },
  {
    date: "2027-02-25", slot: "mistakes",
    title: "Mistake: treating AI valuations as gospel",
    main: "AVMs and AI 'home value' answers: how they work, typical error ranges (cite the source), why they miss condition and micro-location, and how sellers anchor on them. The fix: show the AVM, explain the gap, defend your CMA.",
    headlines: ["Freddie Mac PMMS"],
    doThisToday: "Look up your next listing's AVMs on three sites and write one sentence explaining each gap to the seller.",
  },
  {
    date: "2027-02-26", slot: "industry",
    title: "Portals, AI search and listing control",
    main: "Portal strategy in the AI era: portal apps inside chat assistants, AI home search, listing standards and who controls listing data. What agents should do about their online presence and reviews.",
    doThisToday: "Ask your three happiest recent clients for a review this week.",
  },
  {
    date: "2027-02-27", slot: "tool-lab",
    title: "Build an AI buyer-search assistant",
    main: "Build-along: turn a buyer consultation into a structured search brief (must-haves, deal-breakers, budget at today's rate), draft MLS search criteria, write a weekly 'new listings' email with why each one fits. Fair-housing guardrails on neighborhood descriptions.",
    doThisToday: "Homework: build the search brief for your most active buyer.",
  },
  {
    date: "2027-02-28", slot: "big-picture",
    title: "Big Tech moves into real estate",
    main: "Google, OpenAI, Apple, Amazon and Microsoft moves that touch home search, mortgage, insurance and smart homes. What's real this quarter, and what agents should do now.",
    doThisToday: "Search your own name and business in two AI assistants and fix anything wrong at the source (profiles, reviews, website).",
  },

  // ── Week 12 ───────────────────────────────────────────────────────────────
  {
    date: "2027-03-01", slot: "week-ahead",
    title: "March: jobs Friday, spring inventory arrives",
    main: "Week ahead: February jobs report (Fri Mar 5, verify), Freddie Mac, Fed speakers before the Mar 16–17 meeting. Spring inventory: new listings trend and what it does to buyer leverage.",
    anchors: ["2027-03-05 February jobs report (verify)"],
    doThisToday: "Make sure every spring listing has a launch date and a photo date on your calendar.",
  },
  {
    date: "2027-03-02", slot: "top-producer",
    title: "Spring listing launch with AI",
    main: "The top producer's 14-day spring launch run with AI: pre-marketing, photo shot list, listing copy, social plan, open house plan, price-feedback loop at day 7 and 14. What stays human: pricing and seller conversations.",
    doThisToday: "Build the 14-day launch checklist for your next listing.",
  },
  {
    date: "2027-03-03", slot: "team-ops",
    title: "Admin and TC workloads: what to automate and what not to",
    main: "Map an ops team's week: which tasks AI should do, which it should draft for review, and which stay human (anything with money movement, legal language, or client judgment). Error budgets and spot checks.",
    doThisToday: "Sort your ops task list into three columns: automate, AI-draft-human-approve, human only.",
  },
  {
    date: "2027-03-04", slot: "mistakes",
    title: "Mistake: AI-drafted contract language",
    main: "Agents asking AI to write addenda, special stipulations or contingency language: unauthorized practice of law risk, state-approved form rules, and the cases where bad language cost a deal. The fix: approved forms, broker or attorney review, AI only for summaries and checklists.",
    headlines: ["Freddie Mac PMMS"],
    doThisToday: "Make a list of your state's approved forms and addenda, and use AI only to summarize them for clients.",
  },
  {
    date: "2027-03-05", slot: "industry",
    title: "Commission settlement check-in",
    main: "Where the commission settlements stand (payments, deadlines, appeals: verify every figure against court or NAR sources), buyer agreements in practice, how buyer-agent compensation is being negotiated, and what's changing in MLS data. February jobs report out at 8:30 a.m. ET: preview only.",
    headlines: ["February jobs report preview"],
    doThisToday: "Practice your buyer-agreement explanation out loud until it's under 60 seconds.",
  },
  {
    date: "2027-03-06", slot: "tool-lab",
    title: "AI home-search and offer prep for buyers",
    main: "Build-along: from a property link to an offer-prep pack: price-history summary, comps to verify, questions for the listing agent, payment at three rates, repair priorities from the disclosure. Human checks at every step.",
    doThisToday: "Homework: build the offer-prep pack for one active buyer.",
  },
  {
    date: "2027-03-07", slot: "big-picture",
    title: "Trust and disclosure in the AI era",
    main: "When should agents disclose AI use: voice clones, AI images, AI-written messages, AI chatbots? What consumers say they want (cite surveys in the brief), what laws require, and how disclosure can build trust instead of hurting it.",
    doThisToday: "Write your one-line AI disclosure for your website and email signature.",
  },

  // ── Week 13 ───────────────────────────────────────────────────────────────
  {
    date: "2027-03-08", slot: "week-ahead",
    title: "Jobs breakdown; NAR sales and CPI before the Fed",
    main: "Break down Friday's February jobs report. Week ahead: NAR February existing-home sales (Tue Mar 9, verify), February CPI (Wed Mar 10), Freddie Mac. The last data before the Mar 16–17 FOMC.",
    anchors: ["2027-03-09 NAR existing-home sales (verify)", "2027-03-10 February CPI (BLS)"],
    doThisToday: "Check every buyer's pre-approval date. Anything older than 60 days gets refreshed this week.",
  },
  {
    date: "2027-03-09", slot: "top-producer",
    title: "AI search is the new portal: getting your name in the answer",
    main: "Will buyers start their search in ChatGPT, Gemini or Perplexity? Inman's report (citing Local Falcon) that 91.5% of top-producing agents never show up in AI search results. How the agents who do show up get cited: consistent profiles, reviews with specifics, local content that answers real questions, structured website data. What's measurable.",
    doThisToday: "Ask three AI assistants 'Who are the best real estate agents in [your city]?' and note who shows up and why. Then write three short FAQ answers for your website that answer real local buyer questions.",
  },
  {
    date: "2027-03-10", slot: "data",
    title: "February home sales: the spring market read",
    main: "Yesterday's NAR February existing-home sales: pace, prices, inventory, months of supply, first-time buyers. Is spring stronger or weaker than last year? February CPI is out at 8:30 a.m. ET today: preview.",
    anchors: ["2027-03-09 NAR existing-home sales (verify)"],
    doThisToday: "Send your sellers a 3-sentence update with the national and local spring numbers.",
  },
  {
    date: "2027-03-11", slot: "data",
    title: "February CPI and the March Fed setup",
    main: "Yesterday's February CPI: headline, core, shelter. What it means for next week's FOMC (Mar 16–17) and the 10-year. Market pricing for the decision. Mistake of the day in Do This Today.",
    headlines: ["Freddie Mac PMMS"],
    anchors: ["2027-03-10 February CPI"],
    doThisToday: "Mistake of the day: tool sprawl. Cancel one AI subscription you haven't used in 30 days.",
  },
  {
    date: "2027-03-12", slot: "industry",
    title: "90 days later: what changed, and next week's Fed",
    main: "The finale of the first 90 days. Look back: rates, sales and inventory then vs now; the biggest AI shifts; which predictions were right and the industry's Q1 (NAR, Inman, portals, brokerages, lawsuits, AI products). Revisit the workflow listeners wrote down on Dec 15. Then preview the Mar 16–17 FOMC: scenarios and what each does to mortgage rates. Preview the next 90 days.",
    anchors: ["2027-03-16 to 03-17 FOMC"],
    doThisToday: "Score yourself: is the task you wrote down on Dec 15 handled by AI now? Pick the next one. Then prepare your 'Fed day' client text for Wednesday.",
  },
];

/** Monday to Friday only: weekends belong to the interview episodes. */
function isWeekday(date: string): boolean {
  const d = new Date(`${date}T12:00:00Z`).getUTCDay();
  return d >= 1 && d <= 5;
}

/** The weekday episodes, numbered 1..65 in date order. */
export const CALENDAR: CalendarEntry[] = ENTRIES.filter((e) => isWeekday(e.date)).map((e, i) => ({ ...e, day: i + 1 }));

/**
 * Bench: the old weekend topics (AI Tool Lab build-alongs, Big Picture essays),
 * unscheduled. Swap one in when a planned weekday topic goes stale.
 */
export const BENCH: Omit<CalendarEntry, "day" | "date">[] = ENTRIES.filter((e) => !isWeekday(e.date)).map(
  ({ date: _date, ...rest }) => rest,
);

export const CALENDAR_END = CALENDAR[CALENDAR.length - 1].date;

export function getCalendarEntry(date: string): CalendarEntry | undefined {
  return CALENDAR.find((e) => e.date === date);
}

/** Integrity check: every weekday from the start to the end, numbered 1..N, no weekends. */
export function validateCalendar(entries: CalendarEntry[] = CALENDAR): string[] {
  const problems: string[] = [];
  let cursor = new Date(`${CALENDAR_START}T12:00:00Z`).getTime();
  entries.forEach((e, i) => {
    while (!isWeekday(new Date(cursor).toISOString().slice(0, 10))) cursor += 86_400_000;
    const expected = new Date(cursor).toISOString().slice(0, 10);
    if (e.day !== i + 1) problems.push(`entry ${i} has day ${e.day}, expected ${i + 1}`);
    if (e.date !== expected) problems.push(`episode ${e.day} has date ${e.date}, expected ${expected}`);
    if (!isWeekday(e.date)) problems.push(`episode ${e.day} falls on a weekend (${e.date})`);
    cursor += 86_400_000;
  });
  return problems;
}

export function weekdayOf(date: string): string {
  return new Date(`${date}T12:00:00Z`).toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" });
}
