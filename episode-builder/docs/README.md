# Success Agent Daily: weekday real estate + AI news show automation

A ~30-minute show on real estate news and AI in real estate, made every
weekday morning by a pipeline and voiced with ElevenLabs. It runs on the
**Success Agent Podcast W/ JP Fluellen** feed Monday to Friday; weekends are
JP's interview episodes. Format: short theme sting → one-line intro ("Welcome to the Success Agent Podcast, the daily podcast with the latest news in real estate and AI") → hook → headlines → one deep
dive → one thing to do today. No long intro. A video version (article
screenshots, lower thirds, a HeyGen avatar on the first 2 and last 1
minutes) goes to YouTube.

| File | What it is |
|---|---|
| [`SHOW_BIBLE.md`](SHOW_BIBLE.md) | Format, segment clock, word budget, writing and video rules. The script writer reads it every run. |
| [`90-DAY-CALENDAR.md`](90-DAY-CALENDAR.md) | All 65 weekday episodes, Mon Dec 14, 2026 → Fri Mar 12, 2027, plus the bench of backup topics (generated). |
| [`THEME_SONG.md`](THEME_SONG.md) | Original theme lyrics + Suno style prompts + how to cut the sting/bumper/outro. |
| [`RESEARCH_2026-12-08.md`](RESEARCH_2026-12-08.md) | The launch research the calendar is built on, with sources. |
| `episode-builder/` (this folder) | The pipeline (bun + TypeScript). `calendar.ts` is the schedule's source of truth. It lives in the Podclick repo but runs on its own: it does not touch Podclick's server, database or queue. |
| `.github/workflows/success-agent-daily.yml` | The weekday schedule (GitHub Actions, Mon–Fri 3:17 a.m. Mountain). |
| Podclick (the rest of this repo) | JP's app. Holds the same schedule on its Content Board (`shows/success_agent_daily.json`) and ships the audio to Buzzsprout. |

## How a weekday morning works

```
3:17 a.m. MT  GitHub Actions starts (cron, Mon–Fri)
  research   Claude + web search/fetch → research.md (every fact dated + sourced)
  script     Claude → script.json (5 segments, 4,200–5,300 words; each line tagged with the
             source to show on screen and a lower-third caption)
  audio      ElevenLabs Text to Dialogue (eleven_v4) in ≤4,000-char chunks
             → ffmpeg: intro sting + voice + topic-switch whooshes + outro, techy music bed
               underneath, loudness -16 LUFS → episode.mp3
  video      Chromium screenshots each source article (headline card if a site blocks it),
             renders branded frames, HeyGen lip-syncs the avatar to the first ~2 min and
             last ~1 min → ffmpeg → episode.mp4 (1080p) + thumbnail.jpg + YouTube chapters
  kit        upload-kit.md: title, description with chapters and sources, file links,
             the Podclick → Buzzsprout steps
  release    PODCLICK_AUTO_PUBLISH=true  → YouTube upload
             otherwise                   → drafts/<date>/… for review
~5:00 a.m. MT  episode (or draft) ready; 6:00 a.m. MT  the planned publish time
```

Review a draft from the workflow run's **Summary** (show notes, word
count, runtime) or download the `podclick-<date>` artifact (MP3, MP4,
thumbnail, script, research brief). Approve it with **Actions → Success
Agent Daily episode → Run workflow**, stage `publish`, the episode date.

**Podcast feed (Buzzsprout):** Podclick does it. With
`DAILY_SHOW_PICKUP=true`, `PODCLICK_GCS_BUCKET=<bucket>`, and the read-only
`PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT` in Podclick's `.env`, Podclick (running on the iMac) checks the bucket every 5 minutes
from 4 a.m. Mountain on show days, uploads `episode.mp3` to Buzzsprout as a
private episode with the title and description from `buzzsprout.json`, and
lines up the 6:00 a.m. release in its queue (cancel or move it there).
By hand: open the episode's post on the Content Board → **Ship to
Buzzsprout**. Podclick must be running for either; if the iMac is off at
6 a.m., the episode goes out when Podclick is next started and you press
the button.

## The schedule in Podclick

`calendar.ts` is the source of truth. After editing it:

```bash
cd episode-builder
bun run render-calendar.ts      # docs/90-DAY-CALENDAR.md
bun run export-schedule.ts      # ../shows/success_agent_daily.json (the Content Board's copy)
```

Then in Podclick's Content Board (`/calendar`) press **Line up show**: it
adds one draft podcast post per episode at 6:00 a.m. Mountain, skipping any
already there. Opening one of those posts → **Draft this episode** opens the
RE Daily Brief generator on that date with the episode's plan, for days JP
wants to record it himself.

## One-time setup

1. **ElevenLabs.** Pick or clone the host voice. A Professional Voice Clone
   of your own voice is the strongest option (record ~30+ min of clean
   audio; clone only your own voice). Copy the voice ID. Optional: a
   second voice ID for the rates/data analyst.
2. **HeyGen (video avatar).** Make an avatar of yourself (your own likeness
   only), copy its avatar ID and an API key. The pipeline sends HeyGen just
   the intro and outro audio (`PODCLICK_AVATAR_MODE=intro-outro`, about 3
   minutes a day). Without a key the video uses a host card instead.
3. **Theme music, bed, transition and brand.** Make the theme song and the
   instrumental background bed in Suno with [`THEME_SONG.md`](THEME_SONG.md)
   (sections 3 and 3b), cut the pieces, and upload them with `logo.png`
   (square) and `host.jpg` (your headshot) to `gs://<bucket>/assets/`.
   The topic-switch sound is built in; `episode-builder/make-sfx.ts`
   makes a custom one with ElevenLabs if you want.
4. **Private storage bucket.** Keep uniform bucket-level access and public-access
   prevention enabled. The GitHub workflow uses Workload Identity Federation
   (`GCP_WIF_PROVIDER` and `GCP_SERVICE_ACCOUNT_EMAIL`) with a dedicated writer
   granted `roles/storage.objectAdmin` on this bucket only. It also needs
   `iam.serviceAccounts.signBlob` on its own service account to create two-hour,
   read-only avatar-audio URLs for HeyGen. Do not grant public `allUsers` access.
   The builder uploads draft files only after checking the combined size is at
   most 1 GiB; it reports `gs://` paths instead of minting public review links.

   Local Podclick uses a **separate read-only service account** with
   `roles/storage.objectViewer` on this bucket. Set
   `PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT` to its email in `.env`. Give the
   authenticated local gcloud user `roles/iam.serviceAccountTokenCreator` on
   that reader account only. Podclick obtains a short-lived token through
   `gcloud auth print-access-token --impersonate-service-account=...`, caches it
   for at most 45 minutes, and never logs tokens or CLI error output.
   `PODCLICK_GCLOUD_PATH` optionally selects the gcloud executable. If the local
   Google login expires, run `gcloud auth login` again; pickup reports an auth
   failure rather than silently treating the episode as missing.

   This reader cannot write objects or deploy compute. No service-account key
   is needed, and organization restrictions on key creation stay intact.
   For installations that already permit keys, `PODCLICK_GCS_CREDENTIALS_FILE`
   remains an optional alternative (ignored file, mode `0600`, relative paths
   resolve from the repository root). Impersonation takes precedence when both
   are set. Custom `PODCLICK_PUBLIC_BASE_URL` hosts never receive a Google token.

5. **YouTube (optional).** In Google Cloud Console: enable YouTube Data API
   v3, make an OAuth client (type Desktop app), set the consent screen to
   **In production** (test-mode tokens expire in 7 days), then run
   `YOUTUBE_CLIENT_ID=… YOUTUBE_CLIENT_SECRET=… bun run youtube-auth.ts`
   and sign in as the channel owner. A video upload uses ~1,600 of the
   default 10,000 daily API units.
6. **PodclickAI repo on GitHub → Settings → Secrets and variables → Actions**
   (the same values as Podclick's `.env`):
   - Secrets: `ANTHROPIC_API_KEY`, `ELEVENLABS_API_KEY`, `GCP_WIF_PROVIDER`,
     `GCP_SERVICE_ACCOUNT_EMAIL`, `GCP_PROJECT_ID`, optional
     `HEYGEN_API_KEY`, `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`,
     `YOUTUBE_REFRESH_TOKEN`
   - Variables: `PODCLICK_GCS_BUCKET`, `ELEVENLABS_VOICE_ID`, optional
     `ELEVENLABS_VOICE_ID_2`, `ELEVENLABS_MODEL` (default `eleven_v4`;
     `eleven_v3` as fallback), `HEYGEN_AVATAR_ID`, `HEYGEN_ENGINE`,
     `PODCLICK_AVATAR_MODE` (`intro-outro` default, `none`, `bookends`,
     `full`), `PODCLICK_VIDEO` (`false` = audio only), `YOUTUBE_PRIVACY`
     (`public`/`unlisted`/`private`), `YOUTUBE_PLAYLIST_ID`,
     `PODCLICK_AUTO_PUBLISH` (leave unset until you trust the drafts)
   - Finally `PODCLICK_ENABLED=true`. The workflow does nothing until then.
7. **Merge to `main`.** GitHub only runs scheduled workflows from the
   default branch.
8. **Do a test run:** Actions → Success Agent Daily episode → Run workflow
   with date `2026-12-14`. Watch and listen to the draft.

## Run it locally

Use Bun 1.4.4 (also pinned in GitHub Actions). The committed version-2
lockfile requires Bun 1.4 or newer.

Keys come from Podclick's `.env` automatically (anything you `export` in
the shell wins). Output lands in `episode-builder/.episodes/<date>/`.

```bash
cd episode-builder
bun install
bun run run.ts --date 2026-12-14 --dry-run       # research + script only (no voice cost)
bun run run.ts --date 2026-12-14 --stage audio   # voice + mix → .episodes/2026-12-14/episode.mp3
bun run run.ts --date 2026-12-14 --stage video   # screenshots + avatar + render → episode.mp4
bun run render-calendar.ts                        # after editing calendar.ts
```

Every stage reuses its output if it exists; `--force` redoes it. Holiday
episodes (Dec 24, 25, 31, Jan 1) are marked evergreen: produce them a few
days early with `--date`. A Saturday or Sunday date does nothing: those
are interview days. If your installed Chromium doesn't match the repo's
Playwright, point `PLAYWRIGHT_CHROMIUM_PATH` at it.

## Rough cost per episode (check your plans)

- **Voice:** ~28–32K characters per episode (~600–700K a month at 21–22
  episodes). At ElevenLabs' published v4 rate (about $0.08 per 1,000
  characters) that's roughly $2.25–2.60 an episode.
- **Avatar (HeyGen), intro-outro mode, ~3 minutes a day:** about $7–15 an
  episode on Avatar IV ($2.31–4.83/min), ~$1.80 on Avatar III ($0.60/min),
  ~$21.60 on Avatar V ($7.20/min). Over the 65-episode run: about
  $450–940 on Avatar IV, ~$117 on Avatar III. A full-length avatar would be
  $70–145 an episode on Avatar IV, which is why it's off by default.
- **Claude** (Opus 5.5, research with ~10–25 web searches + script):
  roughly $1–3 an episode.
- **YouTube, storage/egress:** free to cents.

## Guardrails built in

- Facts only from the dated research brief; unconfirmed items are said as unconfirmed.
- No URLs in spoken lines; all sources in the show notes and the video description.
- Fair-housing, privacy and "not legal/tax advice" rules in the show bible.
- AI-production disclosure in every sign-off, on the end card, in the description,
  and YouTube's synthetic-media flag set on upload.
- Drafts by default; auto-publish is an explicit switch.
