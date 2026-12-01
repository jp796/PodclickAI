# PodClick Podcast Growth and Monetization Spec

> Written 2026-12-01. Figures come from research run that day. "Primary" means read on the vendor's own page; "secondary" means a third-party summary that still needs a direct check. Prices under "Starting rate card" are a proposal to test, not a benchmark.

## 0. How every piece is built (the ladder)

Each automation below sits on the lowest rung that holds:

| Rung | Meaning |
|---|---|
| 1 | Scheduled script, no judgment, free per run |
| 2 | Scheduled small-model call: classify, extract, or draft from pasted input, JSON out, script-checked |
| 3 | Big model, only for what rung 2 fails |
| 4 | JP: anything that sends, charges, signs, or publishes |

Standing rules from the codebase still apply: all drafted copy goes through `getBrandContext()`, every send lands on the Punch List as a pending draft, and nothing auto-sends.

## 0a. Where the show stands today (first reading, 2026-12-01)

From the first Buzzsprout reading taken through the new Analytics page:

- 175 episodes, 893 downloads all-time.
- Median 4 downloads an episode; best episode 36 (Chris Gavre). Recent guest episodes run 9 to 27.
- About one episode every 14 days over the last ten.
- At these numbers a CPM-priced mid-roll is worth about $0.10 an episode.

What that changes in this plan:

- **Ads are not the first lever.** The show is below the 28-download top-half line and far below the 200-download floor for sponsorship. Sections 3.1 to 3.3 are built and priced for later; do not spend selling time on them yet.
- **Audience first (sections 4 and 5).** Guest episodes already pull 3 to 9 times the median, so the guest pipeline and the guest share kit are the highest-return builds.
- **Money now comes from the room, not the reach.** Affiliates for tools you already use (3.4), paid directory listings (6), and deals and relationships that start with a guest invitation are worth more than spots at this size. A local sponsor buys the association and the content, so the flat-rate presenting package can still be sold on those terms, but expect it to be a relationship sale.
- **Cadence.** Weekly publishing is the single cheapest change: the readings will show within 30 days whether it moves the median.

## 1. Hosting (built on this branch)

- `services/hosting/`: show and episode store, RSS renderer, feed validator, storage backend (local disk now, Cloudflare R2 when keys exist).
- Test show `podclick-test` runs beside the live Buzzsprout show. No redirect is emitted for the live show.
- **Open step (rung 4):** create an R2 bucket and API token, point a subdomain at it, add the five settings to `.env`. Then the same publish call writes to R2 and the feed can be followed by URL on a phone.
- **Cutover (later, rung 4):** regenerate the real show with its original GUIDs, diff against the Buzzsprout feed, then set the 301 redirect.

## 2. Analytics (built on this branch)

- **A1, rung 1:** daily 05:10 reading of Buzzsprout per-episode download totals into `data/hosting/analytics/snapshots/`. Buzzsprout exposes only a running total, so trends are differences between days. Seven-day numbers need 7 days of readings, thirty-day numbers need 30.
- **A2, rung 1:** `/analytics` page: totals, trend, per-episode table, and what a spot is worth.
- **A3, rung 1 (next):** OP3 prefix on self-hosted enclosures. Format is `https://op3.dev/e/` plus the media URL without `https://` (primary). Free, but every show's stats page is public. Token from `https://op3.dev/api/keys`.
- **A4, rung 1 (next):** catalog share: downloads landing on episodes older than 30 days. This is the number that says whether the back catalog is compounding.

## 3. Monetization

### 3.1 What the market pays

- Host-read, baked-in: 30 seconds $18-22 CPM, 60 seconds $24-26 CPM; Business category averages $30, the highest listed (Libsyn Ads, primary).
- By slot: mid-roll $25-40, pre-roll $15-30, post-roll $10-20 (secondary).
- CPM only works at scale. 100 downloads at $30 CPM is $3 a spot. Below roughly 1,000 downloads an episode, sell flat-rate.
- Small-show flat rates: $15-40 a slot (Podcorn guidance, secondary); $150-500 an episode for local or niche sponsors; one documented 420-download show at $250 a month for two mid-rolls (vendor blogs, secondary).
- Buzzsprout's own guidance: sponsorship is not worth pursuing under about 200 downloads an episode (secondary).

### 3.2 Starting rate card (proposal)

Sell the audience, not the download count: local investors, agents, and owners in Springfield MO and Cheyenne WY. See section 0a: at today's numbers these are relationship sales, not ad buys.

| Package | What the sponsor gets | Start at |
|---|---|---|
| Single mid-roll | One 60-second host-read spot, link in show notes | $100 an episode |
| Single pre-roll | One 30-second host-read spot | $50 an episode |
| Presenting sponsor | 4 episodes: mid-roll, show-notes link, YouTube description link, one Short tagged | $500 a month |
| Directory listing | Featured page in the directory (section 6) | $49 a month |

Rule for raising prices (rung 1): once the 30-day median passes 1,000 downloads, the card switches to the higher of flat rate or CPM at $25 pre-roll and $30 mid-roll.

### 3.3 Sponsor automation

| ID | Rung | Task | Check |
|---|---|---|---|
| S1 | 1 | Monthly: recompute the rate card from the 30-day median and write `rate_card.json` | numbers parse, floor respected |
| S2 | 2 | Per prospect in `sponsors.json` (batch 12): return `{category, fit 1-5, angle, confidence}` from the pasted record | schema, confidence at least 0.8 or review queue |
| S3 | 2 | Per fit-4+ prospect: draft a pitch from a template plus pasted show stats and rate card | length cap, no invented numbers (every figure must appear in the input), `{{LINKS}}` token only |
| S4 | 4 | JP approves and sends from the Punch List (existing Gmail send-as gate) | n/a |
| S5 | 1 | Follow-up drafts at day 4 and day 10 if no reply is logged | date math |
| S6 | 1 | Slot inventory: episodes times slots, sold versus open; feeds the existing `select_sponsor` rotation | totals reconcile |
| S7 | 1 | Monthly sponsor report: downloads for each episode that carried their spot | sums match the readings |
| S8 | 4 | Invoice through Stripe; JP confirms each charge | n/a |

### 3.4 Affiliates

Verified terms (primary unless noted):

| Program | Commission | Signup |
|---|---|---|
| GoHighLevel | 40% recurring monthly | https://affiliate.gohighlevel.com/ |
| DealMachine | 20-50% lifetime recurring (tier rules not published) | https://www.dealmachine.com/affiliate-partners |
| ElevenLabs | up to 22% for the first 12 months | https://elevenlabs.io/affiliates |
| Riverside | about 20% recurring, 60-day cookie (secondary, sources conflict) | https://www.rewardful.com/saas-affiliate-programs/riverside |

Not yet confirmed: PropStream, BatchLeads, REsimpli, Carrot, Descript, Buzzsprout, Audible. Apply only to tools actually used on the show.

| ID | Rung | Task | Check |
|---|---|---|---|
| F1 | 1 | `affiliates.json` registry: program, link, terms, disclosure line | schema |
| F2 | 2 | Per episode: from the pasted transcript, list registry tools that were mentioned, with the timestamp | every tool must exist in the registry |
| F3 | 1 | Insert tracked links and the disclosure line into show notes and the YouTube description | link count equals F2 count, disclosure present |
| F4 | 1 | Click tracking through GHL trigger links (already in the stack), read back weekly | counts are integers |
| F5 | 1 | Analytics page: clicks and reported commissions per program | totals reconcile |

### 3.5 Platform programs

| Program | Bar to clear |
|---|---|
| Spotify Partner Program | 1,000 engaged listeners and 2,000 hours in 30 days, 3 episodes (primary, Jan 2026) |
| YouTube Partner Program | 1,000 subscribers plus 4,000 watch hours in 12 months, or 10M Shorts views in 90 days (primary) |
| Buzzsprout Ads | 1,000 downloads in 30 days, 5+ episodes of 23+ minutes (primary). Lost at cutover to self-hosting. |
| Apple Podcasts Subscriptions | $19.99 a year; Apple keeps 30% in year one, 15% after (secondary) |

## 4. Audience growth

| ID | Rung | Task |
|---|---|---|
| G1 | 1 | Every episode already yields Shorts; add one fixed end-card line and the follow link to each |
| G2 | 2 | Three title options per episode from the pasted transcript summary, scored against a fixed checklist; JP picks |
| G3 | 1 | Guest share kit: the existing guest asset email gains a pre-written post and a direct ask to share and to introduce two future guests |
| G4 | 1 | Transcript page per episode on the directory site (section 6) for search traffic |
| G5 | 2 | One lead magnet line per episode drafted from the transcript; signup goes to GHL |
| G6 | 1 | Review ask rotated into the outro every fourth episode |
| G7 | 4 | Feed swaps and guest appearances on neighboring shows |

Benchmarks to steer by (Buzzsprout platform stats, secondary, exact month unconfirmed): 28 downloads in the first 7 days puts an episode in the top half, about 104 in the top quarter, about 428 in the top 10%.

## 5. High-profile guests

| ID | Rung | Task | Check |
|---|---|---|---|
| H1 | 1 | Target table: name, tier A/B/C, platform, audience size, contact, status | schema |
| H2 | 2 | Per target: personalized invite from the pasted bio and one recent post, under 120 words | word cap, names match input |
| H3 | 4 | JP approves and sends | n/a |
| H4 | 1 | Follow-up drafts at day 4 and day 10; booking link is the GHL calendar | date math |
| H5 | 2 | Pre-interview brief: 8 questions from the pasted bio and two source links | question count |
| H6 | 1 | After each episode, the two introductions from G3 are added to H1 |

Work the ladder: book C-tier first, use each published episode as proof for the tier above. Reported reply rates of 45-85% for host invitations are vendor best cases; treat them as a ceiling. PodMatch (about $6 a month for hosts, secondary) is the cheapest source of pre-qualified guests.

## 6. Directory

Assumed meaning: a public directory of guests, sponsors, and local real-estate professionals featured on the show. Confirm before building.

- Static pages generated by PodClick and written to the same R2 bucket: one page per guest and sponsor with the episode player, a transcript excerpt, contact links, and structured data.
- Seeded from `sponsors.json` (already a prospect directory) and the guest list.
- Free basic listing for every guest; paid featured listing on the rate card. A listing is also the low-cost first yes that leads into a spot sale.
- D1 rung 1 render pages; D2 rung 2 draft each 80-word profile from pasted material; D3 rung 4 JP approves before a page goes live.

## 7. Episode count and return

No dataset ties a specific episode count to growth; the common "most shows quit by episode 7 to 10" claim has no source behind it. What is measurable:

- Only about 15% of the 3.8M podcasts in Listen Notes published an episode in 2026 (secondary). Staying weekly is itself the filter.
- Hard gates by count: 3 episodes for Spotify's program, 5 episodes of 23+ minutes for Buzzsprout Ads. Everything after that is download-based.
- The number that unlocks money is about 250 downloads an episode at 30 days: at four to five episodes a month that clears 1,000 downloads in 30 days and sits above the 200 floor for flat sponsorship.

Return model the Analytics page will compute (rung 1, inputs from JP: hours per episode, value of an hour, monthly tool cost):

- Cost per episode = hours times hourly value, plus tools divided by episodes that month.
- Revenue per episode = sponsor fees + affiliate commissions + profit from deals tagged to the show in GHL.
- Break-even episode = the first episode where cumulative revenue passes cumulative cost.

Review gates at episodes 12, 26, and 52 (one, two, and four quarters of weekly publishing; this cadence is a planning choice, not a statistic). At each gate: is the 30-day median rising, is catalog share above zero and growing, and has revenue per episode passed cost. Two "no" answers in a row means change the format or the audience, not the count.

## 8. Build order

1. This branch: hosting core, test show, analytics readings and page.
2. R2 keys, test show on a phone, OP3 prefix (A3, A4).
3. Rate card, slot inventory, sponsor report (S1, S6, S7), then prospect scoring and pitch drafts (S2, S3, S5).
4. Affiliate registry and link insertion (F1 to F5).
5. Guest pipeline (H1 to H6) and share kit (G3).
6. Directory (D1 to D3) and transcript pages (G4).
7. Return model on the Analytics page (section 7).
