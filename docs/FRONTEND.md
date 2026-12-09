# PodClick Frontend Reference

## October 1 — one app shell (`podclick-nav.js`)

`frontend/static/podclick-nav.js` renders the **only** site navigation, `<nav id="pc-shell" aria-label="PodClick">`, on every page except `/onboarding`. Billing is script-free, so it has no shell either. Styles live in `podclick-design.css` (`.pc-shell*`, `.pc-link`, `.pc-cta`, `.pc-subtabs`, `.pc-page-title`, `.pc-upload-*`). At ≥1024px it is a fixed 232px left sidebar, and `body.pc-shell-on` gets `padding-left`. Below that it is a fixed 56px top bar (brand, Upload, menu) with a slide-in drawer, and `--pc-sticky-top` offsets page-local sticky bars. The served (and only) copy is `frontend/static/podclick-nav.js`; the old repo-root mirror no longer exists. Bump `?v=` on every page after editing either file (current `20261001-2`).

**IA** (updated 2026-10-03) — Home: Walk-through · Create: Studio, Social, Video / VSL, Brand · Plan & publish: Calendar, Job Site (also active on `/project/*`) · Grow: Scout, Crew (`/agents`) · Foundation: Foundation, Blueprint, Permit, Legacy builder (`/legacy/episode-builder`). `/` is no longer a page: it 302s to `/projects`, the one front door. Upload stays one obvious path: the shell's Upload button.

| Shell function | Purpose |
|---|---|
| `firstRunGate()` | Redirects to `/onboarding` until `/api/onboarding/state.completed_at`; a sessionStorage latch prevents loops |
| `isActive(item)` | Path match (exact for `/`, prefix plus `match[]` otherwise) → `.pc-active` + `aria-current` |
| `buildShell()` / `inject()` | Build and prepend the nav + scrim; add `body.pc-shell-on`; never replaces page markup |
| `ensureDesignCss()` | Injects `/podclick-design.css` if a page has no link to it |
| `wireDrawer(nav, scrim)` | Mobile drawer: burger toggle, scrim click, Escape, link click, auto-close on resize to desktop |
| `startUpload()` / `openUploadDialog(file)` | Any `[data-pc-upload]` click opens a file picker (`UPLOAD_ACCEPT` mirrors the server whitelist), then a dialog. It sends an XHR POST to `/api/projects/from-upload` with progress and redirects to `/project/{id}`; errors show inline with a retry. Exposed as `window.PodClickUpload.open()` |
| `focusStudioUpload()` | `/studio#upload` fallback: calls the page's `dcSkip()`, stops any late camera stream, scrolls to and flashes `#upload-tray` |

Page conventions: no page-local site nav. Pages without a hero use `.pc-page-title`. In-page tabs use `.pc-subtabs` (index Podcast workspace, Social Studio tools, Scout PLAN/CREATE/GROW/BOARD) as `role="group"` divs, so each page has exactly one `<nav>`. Remaining off-token colors are listed in `docs/UI_CONSISTENCY.md`.

## September 25 — SaaS follow-up

`frontend/billing.html` is a server-served, script-free local setup screen at `/billing`. It deliberately collects no payment while real customer authentication and Stripe setup are incomplete. The outer deployment perimeter covers this page along with every existing studio route.

The marketing page is isolated in `../podclick-marketing` with its own source repository and owner-private Sites publication. It uses original studio imagery and an explicitly illustrative release-plan card, contains no real episode/customer data, and does not claim signup or payment is available. Marketing work must not expose or import this single-owner studio.

## September 25 — studio polish and publishing autopilot

- `frontend/index.html` loads the versioned shared design CSS and uses the scoped `podclick-studio` layout: workspace navigation, local tools, output mode, episode assembly, contextual review guidance, and history. Existing file inputs, upload actions, tab IDs, and processing APIs remain in place.
- `frontend/projects.html` is the episode library: search, sorting, contextual next actions, and honest overdue-release status. `isOverdue`, `needsAttention`, and `projectNextAction` keep the status/next-action logic consistent; an elapsed scheduled date alone never proves publication.
- `frontend/project.html` exposes an expandable Publishing autopilot console above the existing transcript/audio/clips/publish workflow. Explicit destination checkboxes, local date/time entry converted to ISO, review/automatic modes, readiness checks, saved-plan controls, and activity come from the real API. Started private uploads are labeled separately from public releases.

| Project function / state | Purpose |
|---|---|
| `autopilotPath`, `autopilotMessage` | Build API paths and display actionable response messages |
| `autopilotFormChanged`, `readAutopilotCandidate` | Preserve unsaved input and validate explicit choices |
| `renderAutopilotReadiness`, `updateAutopilotControls`, `renderAutopilot` | Render checks, plan/action state, blockers, and enabled controls |
| `loadAutopilot`, `checkAutopilotReadiness` | Read current state or perform a read-only candidate preflight |
| `saveAutopilotPlan`, `controlAutopilot` | Save explicit plans and approve/pause/resume/cancel |
| `_apData`, `_apDirty`, `_apBusy`, `_apTimer`, `_apLoading` | State, unsaved-form protection, and 15-second polling of saved active plans |

Home-page helpers: `updateStudioGuidance()` derives file count and next action from actual slots/processing state; `initStudioShell()` sets up keyboard-accessible upload headers (site navigation comes from the shell); `studioEscapeHtml()` protects dynamic queue output; `renderQueueEntry()` presents retry/error states; `showQueueError()` displays failed actions. `queuePublishNow`, `queueCancel`, and `queueReschedule` accept an initiating button, check HTTP results, and restore controls after errors. `openScheduler()` defaults to 09:00 local time.

The legacy release queue shows retry attempts, next retry time, provider errors, and explicit failed-release recovery. Mutation responses must be checked before reporting success. Phone-width layouts collapse to one column; tool/navigation strips remain scrollable within their own containers.
> Last updated: 2026-05-26 | Update on new functions or state changes.

## Files
- `frontend/youtube-studio.html` — Click Studio / Market Scout (~2,805 lines, 66 JS functions)
- `frontend/studio.html` — Recording studio + teleprompter (~1,300 lines)
- `frontend/social-studio.html` — Social Studio (Post Forge, Calendar, Hashtag Lab, Repurpose Hub) (~1,360 lines)
- `frontend/brand-studio.html` — Brand Studio (~2,000 lines)
- `frontend/blueprint.html` — Blueprint auto-generation (Step 5 — Phase 1)
- `frontend/foundation.html` — Foundation intake (Step 1–4 — Phase 1)

---

## blueprint.html — Global State

| Variable | Purpose |
|----------|---------|
| `_draftData` | Raw response from `/api/blueprint/auto-generate` (null until built) |
| `_alreadyExisted` | `true` when a populated Blueprint was overwritten — drives overwrite warning |

---

## blueprint.html — JS Functions

| Function | Description |
|----------|-------------|
| `loadFoundationStatus()` | GET `/api/foundation/status`, update Foundation tier tile; disable build button if not_ready |
| `computeTier(n)` | Returns `{label, cls}` for sample count n. Tiers: not-ready/thin/solid/deep |
| `startBuild()` | POST `/api/blueprint/auto-generate`, show spinner, call `populateDraft()` on success |
| `populateDraft(d)` | Populate tone chips, cadence, POV, humor, vocabulary, audience, pain points, pillars, raw JSON |
| `confirmBlueprint()` | UX confirmation only — Blueprint already saved by service on auto-generate |
| `discardDraft()` | Hide draft panel, clear `_draftData`, re-enable build button |
| `bpToast(msg, kind)` | Show notification toast (info/success/error) |
| `escHtml(str)` | HTML-encode `& < > "` |

---

## youtube-studio.html — Global State

| Variable | Purpose |
|----------|---------|
| `activeJobId` | Current Market Scout job UUID being polled |
| `pollTimer` | setInterval handle for job polling (2000ms) |
| `currentScript` | Last generated script object (from `/api/yt/script`) |
| `currentTopic` | Topic string for current script session |
| `currentCity` | City string for current script session |
| `_lastFormulaData` | Last Script Lab result (hook/cta/outline/end/ideas) |
| `_scriptMode` | `'bullets'` or `'full'` — current Script Lab display mode |
| `window.allVideos` | Normalized video array for Top Performers grid |
| `window.spyCity` | City used in last Market Scout run |
| `window.videoSortKey` | `'views'` \| `'viral'` \| `'likes'` |
| `window.spyResult` | Raw result object from last completed spy job |
| `STEPS` | Array of 7 `{key, label}` — matches backend `step_statuses` keys exactly |
| `SAVED_MARKET_KEY` | localStorage key: `'podclick_saved_market'` |
| `repurposeOutputs` | Object `{shorts, instagram, tiktok, blog}` — toggles |
| `PILLAR_STYLES` | Map of pillar name → CSS color class |
| `SHOOT_DAYS` | `['Mon'...'Sun']` — days scheduler |

---

## youtube-studio.html — JS Functions

### Navigation & Tabs
| Function | Description |
|----------|-------------|
| `switchTab(name)` | Switch main panel: 'plan'\|'create'\|'grow'\|'board' |
| `switchResultTab(name)` | Switch result sub-tabs: 'viral'\|'standards'\|'searches'\|'channels' |
| `openPanel(panelId)` | Show a panel by ID, hide others |

### Market Scout (Competitor Spy)
| Function | Description |
|----------|-------------|
| `runCompetitorSpy()` | POST to `/api/yt/competitor-spy`, starts `startPolling()` |
| `startPolling(jobId)` | Sets `pollTimer`, calls `pollJob()` every 2000ms |
| `pollJob(jobId)` | Fetches job status, updates progress bar + step UI; on complete → 800ms delay → show report |
| `buildStepsUI(stepStatuses)` | Renders step rows with pending/running/completed/failed states |
| `showReport(result)` | Populates report panel quadrants (market_demand, best_format, etc.) |
| `renderResultTabs(result)` | Renders all result sub-tabs: viral, standards, searches, channels |
| `renderVideoGrid()` | Renders Top Performers cards — orange score badge, Popular flag, clickable thumbnail/title/channel links, Remix in my voice button. Card shape: score (float, views/subs from API), popular (bool, score>=1.5) |
| `sortVideos(key)` | Re-sorts `window.allVideos` by 'views'\|'viral'\|'likes', re-renders grid |
| `openScoutRemix(title, channel, views, score, popular, market)` | Opens Scout remix modal — "Remix in my voice". POSTs to `/api/yt/scout-remix`. Only LLM call in Scout. |
| `runScoutRemix()` | Executes Foundation-powered remix via `/api/yt/scout-remix`. Shows foundation_not_ready error if < 5 samples. |
| `copyScoutRemix()` | Copies hook/concept/angle/cta to clipboard from Scout remix modal |
| `openThumbRemix(title, thumbnail, url, city)` | Opens thumbnail remix modal with competitor analysis |
| `timeAgo(iso)` | Converts ISO date string to "3mo ago" format |

### Script Lab
| Function | Description |
|----------|-------------|
| `runScriptBuilder()` | POST to `/api/yt/script-formula`, populates Script Lab UI |
| `setScriptMode(mode)` | Toggle 'bullets' (outline view) or 'full' (assembled script) |
| `_assembleFullScript(data)` | Uses generated full_script, falling back to hook + early_cta + body_sections/body_outline + end_screen |
| `sendToTeleprompter()` | Writes script to localStorage, opens `/studio` in new tab |
| `copyFullScript(btn)` | Copies assembled full script to clipboard |
| `copySection(elId, btn)` | Copies text content of a DOM element |

### SEO Package
| Function | Description |
|----------|-------------|
| `generateSEO()` | POST to `/api/yt/seo-package` using `currentScript` |
| `generateSEOFromFormula()` | Generate SEO from Script Lab result |
| `renderSEO(data)` | Renders title/description/tags into SEO panel |
| `renderScript(data)` | Renders script sections with copy buttons (older path) |

### Adapt Concept Modal
| Function | Description |
|----------|-------------|
| `openAdaptModal(title, city)` | Opens Remix Concept modal |
| `runAdaptConcept()` | POST to `/api/yt/adapt-concept` |
| `adaptedScriptIt()` | Hand adapted concept to Script Builder |
| `scriptIt(topic, city)` | Convenience: set topic/city + open Script Builder |
| `scriptItFromStandard(formatName, city)` | Script from a market standard format |

### Topic Finder
| Function | Description |
|----------|-------------|
| `runTopicFinder()` | POST to `/api/yt/content-calendar`, render Trend Radar topic cards with Schedule/Write actions |

### Video Advisor
| Function | Description |
|----------|-------------|
| `runVideoAdvisor()` | POST to `/api/yt/video-advisor` |
| `setAdvisorMode(mode)` | Toggle advisor mode ('video'\|'channel') |

### Pillar Planner
| Function | Description |
|----------|-------------|
| `runPillarPlanner()` | POST to `/api/yt/pillar-plan` |
| `togglePillarPlanner()` | Show/hide pillar planner UI |
| `writeThisPillarIdea(idea, market, pillar)` | Send pillar idea to Script Builder |
| `useTopicInCreate(topic)` | Send Trend Radar/Pillar Planner topic into Create Script Builder |
| `addTopicToSchedule(topic)` | Add topic object to Content Scheduler queue |
| `addPillarIdeasToSchedule(ideas, market, pillar)` | Add all ideas from one pillar into scheduler queue |
| `addTrendTopicsToSchedule(itemsJson, city)` | Add all Trend Radar result topics into scheduler queue |

### Cover Forge (Thumbnails)
| Function | Description |
|----------|-------------|
| `setCoverForgePhotoMode(mode)` | Toggle Upload / AI Persona visual state |
| `toggleCoverForgeAdvanced()` | Show/hide reference thumbnail, market, pillar, emotion, and home-tour controls |
| `loadAiPersona()` | GET `/api/yt/ai-persona`, refresh persona photo state |
| `openAiPersonaManager()` | Open AI Persona Library modal |
| `triggerAiPersonaUpload(shotType)` | Open file picker for headshots, body shots, or expressions |
| `uploadAiPersonaPhotos(files, shotType)` | POST persona images with `FormData` |
| `renderAiPersonaSummary()` | Update Cover Forge persona count/avatar summary |
| `renderAiPersonaGrid()` | Render AI Persona Library photo cards |
| `selectAiPersonaPhoto(photoId)` | Select primary persona photo for thumbnail previews |
| `deleteAiPersonaPhoto(photoId)` | DELETE selected persona photo |
| `primaryPersonaPhoto()` | Resolve selected or first persona image |
| `startCoverForgeProgress()` | Show staged thumbnail generation pipeline with countdown |
| `updateCoverForgeProgress(forcePercent)` | Animate analyzing/layout/design/generation/quality steps |
| `finishCoverForgeProgress()` | Complete progress state before revealing thumbnails |
| `stopCoverForgeProgress()` | Clear Cover Forge progress interval |
| `renderCoverForgeSteps(activeIndex)` | Render step statuses for thumbnail generation |
| `formatCoverForgeTime(totalSeconds)` | Format countdown as M:SS |
| `coverForgePalette(index, variant)` | Pick preview palette for generated thumbnail card |
| `thumbnailTextLines(text)` | Split 3-5 word thumbnail text into bold preview lines |
| `runCoverForge()` | POST to `/api/yt/cover-forge`, animate pipeline, render thumbnail previews |
| `goToCoverForge()` | Switch to Cover Forge panel |

### Repurpose Engine
| Function | Description |
|----------|-------------|
| `runRepurposeEngine()` | POST to `/api/yt/repurpose` |
| `toggleRepurposeOutput(key)` | Toggle shorts/instagram/tiktok/blog output types |

### Lead Page Generator
| Function | Description |
|----------|-------------|
| `runLeadPageGenerator()` | POST to `/api/yt/lead-page` |

### Scheduler
| Function | Description |
|----------|-------------|
| `loadSchedule()` | GET `/api/yt/scheduler` + render shoot days |
| `saveSchedule()` | POST `/api/yt/scheduler/save` with shoot days, queued topics, and market |
| `initScheduler()` | Initialize scheduler state + load |
| `renderShootDays()` | Render weekly shoot day selector |
| `toggleShootDay(day)` | Add/remove day from `selectedDays` Set |

### Utilities
| Function | Description |
|----------|-------------|
| `escHtml(str)` | HTML-encodes `& < > "` — use for all user content in HTML |
| `safeAttr(v)` | `JSON.stringify(v)` + `.replace(/'/g, "&#39;")` — for single-quoted onclick attrs |
| `copyText(btn, text)` | Clipboard write with execCommand fallback + `flashCopied` |
| `flashCopied(btn)` | Button flash "✓ Copied!" for 2s |
| `fmtNum(n)` | Format number: 1234567 → "1.2M", 1234 → "1.2K" |
| `timeAgo(iso)` | ISO date → "3mo ago" |
| `loadSavedMarket()` | Read localStorage `podclick_saved_market`, populate all city fields |
| `saveMarket(value)` | Write city to localStorage |
| `compClass(val, direction)` | Competitive analysis CSS class |
| `closeModal(modalId)` | Hide modal overlay |
| `closeModalById(id)` | Alias for closeModal |
| `openScriptBuilder()` | Switch to Script Lab panel |

---

## Encoding Conventions (CRITICAL — breaks buttons if wrong)

### Double-quoted `onclick=""` attrs — use `.replace(/"/g, "&quot;")`
```javascript
// Correct: JSON.stringify inside double-quoted attr
`onclick="copyText(this, ${JSON.stringify(text).replace(/"/g, '&quot;')})">`
// The browser decodes &quot; → " before executing onclick
```

### Single-quoted `onclick=''` attrs — use `safeAttr()`
```javascript
// Correct: safeAttr handles both " and ' escaping
`onclick='openAdaptModal(${safeAttr(v.title)}, ${safeAttr(city)})'`
// JSON.stringify wraps in " (fine in single-quoted attr)
// &#39; prevents apostrophes in titles from breaking the attribute
```

### Direct DOM — use `data-text` + addEventListener
```javascript
// For bullets/idea lists where text contains arbitrary content:
btn.dataset.text = points[i];
btn.addEventListener('click', () => copyText(btn, btn.dataset.text));
```

---

## studio.html — Key Functions

### Publish Modal
| Function | Description |
|----------|-------------|
| `openPublishModal()` | Guard-checks recordingBlob, pre-fills YouTube title from topic field, opens `#publish-modal` |
| `closePublishModal()` | Removes `.open` class, collapses YouTube sub-panel |
| `expandYouTubeTile()` | Toggles YouTube sub-panel (channel/title/privacy inputs) and `.expanded` grid class |
| `publishToPodcast()` | Closes modal then calls `_doPodcastPublish()` |
| `publishToTelegram()` | Closes modal, POSTs blob to `/api/studio/publish/telegram`, toasts result |
| `publishToYouTube()` | Stub — closes modal, toasts instruction to use Dashboard after podcast publish |

### Core Studio
| Function | Description |
|----------|-------------|
| `loadTodayTopic()` | Fetch `/api/studio/today-topic` → populate topic/pillar/market fields |
| `generateScript()` | POST `/api/studio/generate-script` → populate textarea + render prompter |
| `checkInboundScript()` | On load: read localStorage `podclick_teleprompter_script`, populate prompter, clear key. Does NOT auto-start camera (user gesture required). |
| `renderPrompter()` | Render script text into teleprompter display; syncs `#cam-overlay-track` when overlay is active |
| `toast(msg, kind)` | Show notification toast (info/success/error) |
| `_doPodcastPublish()` | (renamed from `publishRecording`) POSTs blob to `/api/run`, redirects to dashboard on success |
| `startCameraAndRecord()` | Start camera then begin recording after 600ms — called from "Record Script" CTA |
| `trayDownload()` | Trigger browser download of the current recording blob as `podclick-take-{timestamp}.webm` |
| `_doYouTubePublishRaw()` | POST recording blob to `/api/studio/publish/youtube` with title/description/privacy from modal fields. Shows file-xfer bar. Stores URL in `state.lastYouTubeUrl`. |
| `publishToYouTube()` | Closes modal, calls `_doYouTubePublishRaw()`, toasts YouTube URL on success |
| `generateShowNotes()` | POST `/api/studio/show-notes` with topic/pillar/market/script → renders markdown into `#shownotes-output` |
| `generateSocialPosts()` | POST `/api/studio/social-posts` with topic/market/episode_url → populates `_socialData` with platform posts |
| `switchPostEpTab(tab, btn)` | Toggle Show Notes / Social Posts tabs in post-episode panel |
| `switchSocialPlat(plat, btn)` | Switch active platform in social posts output (linkedin/facebook/instagram/x) |
| `copyPostEp(elId, btn)` | Copy text content of a post-episode output element to clipboard |

### Device Check Modal (pre-studio setup)
| Function | Description |
|----------|-------------|
| `dcInit()` | Called on page load — requests `getUserMedia`, populates device dropdowns, shows preview in `#dc-video` |
| `_dcPopulateDevices()` | `enumerateDevices()` → fill `#dc-cam-select` and `#dc-mic-select`. Flags iPhone/Continuity cameras with 📱 and sets the `#dc-cam-hint` setup tip. |
| `dcRefreshDevices()` | Re-runs `_dcPopulateDevices()` (🔄 button) — use after connecting an iPhone mid-setup so it appears without a page reload. |
| `dcSwitchDevice()` | Stop current `_dcStream`, restart with selected `deviceId` from dropdowns |
| `dcToggleCam()` | Enable/disable video tracks in `_dcStream`; show/hide `#dc-video` preview |
| `dcToggleMic()` | Enable/disable audio tracks in `_dcStream` |
| `dcSetHeadphones(val)` | Toggle headphones Yes/No button styles (visual only) |
| `dcEnterStudio()` | Transfer `_dcStream` → `state.camStream` without second `getUserMedia`; attach audio analyser; close modal; call `checkInboundScript()` |
| `dcSkip()` | Stop `_dcStream`; close modal; call `checkInboundScript()` — enters studio without camera |

### Teleprompter Overlay
| Function | Description |
|----------|-------------|
| `enterOverlay()` | Show `#cam-overlay` inside `#preview-shell`; mirror prompter track HTML; sync transform; recalc `promptMaxScroll` |
| `exitOverlay()` | Hide `#cam-overlay`; restore `promptMaxScroll` |
| `getSrAlpha()` | Map Responsiveness slider (0.005–0.08) → EMA alpha (0.10–0.85). Cold-start logic lives in `onresult` handler. |

---

### Screen Recorder
| Function | Description |
|----------|-------------|
| `recToggle()` | Start or stop the screen recording (called by the big record button) |
| `recStart()` | `getDisplayMedia()` + optional mic mix → `MediaRecorder.start()` → timer running |
| `recStop()` | `MediaRecorder.stop()` → `_recShowPreview()` after `onstop` fires |
| `_recShowPreview()` | Creates `URL.createObjectURL(_recBlob)` → populates `<video>` preview, shows preview state |
| `recDownloadWebM()` | Create anchor + click to download raw WebM blob |
| `recConvertMP4()` | POST WebM blob to `/api/screen-record/convert`, receive MP4 blob, trigger download |
| `recReset()` | Clear blob/state, return to idle/record UI |
| `_recFmtTime(s)` | Format seconds → `MM:SS` string |

---

---

## foundation.html — Global State

| Variable | Purpose |
|----------|---------|
| `ivState` | Card 1 state machine: `idle` \| `asking` \| `recording` \| `submitting` \| `done` |
| `ivQuestionIdx` | Current question index (0–7) in voice interview |
| `ivMediaRecorder` | Active `MediaRecorder` instance for voice interview |
| `ivChunks` | Recorded audio chunks array (cleared per question) |
| `ivTimerInterval` | `setInterval` handle for recording timer |
| `ivSeconds` | Elapsed recording seconds for timer display |
| `uploadFile` | `File` object selected/dropped for Card 2 upload (null if none) |
| `totalSamples` | Running total sample count (loaded from status, incremented on ingest) |
| `sessionPoured` | Samples added this session (resets on reload) |

---

## foundation.html — JS Functions

### Card 1 — Voice Interview
| Function | Description |
|----------|-------------|
| `startInterview()` | Show question panel, hide intro/done; call `loadQuestion(0)` |
| `loadQuestion(idx)` | Display question text + counter, reset record button state and timer |
| `startRecording()` | `getUserMedia` → `MediaRecorder.start()`, tick timer, update button |
| `stopAndSubmit()` | `MediaRecorder.stop()`, triggers `onstop` → `submitIvBlob()` |
| `submitIvBlob(blob, questionText)` | POST blob to `/api/foundation/transcribe-and-ingest`, call `addFeedItem()`, auto-advance |

### Card 2 — Upload Audio / Video
| Function | Description |
|----------|-------------|
| `setUploadFile(f)` | Store file ref, show filename + size, enable upload button |
| `uploadAudio(file, single)` | XHR POST to `/api/foundation/transcribe-and-ingest` with progress bar; calls `addFeedItem()` on success |

### Shared — Card 3 & status
| Function | Description |
|----------|-------------|
| `loadStatus()` | GET `/api/foundation/status`, set `totalSamples`, update tier badge |
| `updateBadge(count)` | Compute tier label (not_ready/thin/solid/deep) + sample count, update `#tier-badge` |
| `pourIt()` | POST `/api/foundation/ingest` with text + `source='written_from_scratch'`, call `addFeedItem()` |
| `addFeedItem(text, source)` | Increment counters, update badge, prepend feed item to `#pour-feed` |
| `fnToast(msg, kind)` | Show notification toast (`info`/`success`/`error`) |

---

## social-studio.html — Global State

| Variable | Purpose |
|----------|---------|
| `_forgeData` | Last Post Forge result `{linkedin, facebook, instagram, x}` |
| `_hashtagData` | Stored hashtag sets `{core, niche, local, trending}` from Hashtag Lab |
| `_calendarData` | Array of calendar entry objects loaded from `/api/social/calendar` |
| `_forgeMode` | Active Post Forge tab: `'idea'`, `'episode'`, or `'template'` |
| `_activeTemplate` | Selected template name in From Template tab |

---

## social-studio.html — JS Functions

### Navigation & Panels
| Function | Description |
|----------|-------------|
| `switchPanel(id)` | Show panel by id (`panel-forge`, `panel-calendar`, `panel-hashtags`, `panel-repurpose`), hide others, update nav pill |

### Post Forge
| Function | Description |
|----------|-------------|
| `switchForgeMode(mode)` | Toggle From Idea / From Episode / From Template tabs; sets `_forgeMode` |
| `switchTemplate(name)` | Set `_activeTemplate`, highlight selected template button |
| `runForge()` | Collect inputs by mode, POST to `/api/social/forge`. On 422 + `foundation_not_ready` → shows `#forge-empty-state` with link to /foundation. On success, shows thin-warning banner if `_foundation_thin`. Calls `renderForgeOutput()`. |
| `renderForgeOutput(data)` | Render LinkedIn/Facebook/Instagram/X/TikTok output blocks with char counts; auto-appends stored hashtags to Instagram if `_hashtagData` present; sets `copyBtn.dataset.text` + addEventListener for each copy button |

### Content Calendar
| Function | Description |
|----------|-------------|
| `loadCalendar()` | GET `/api/social/calendar`, store in `_calendarData`, call `renderCalendar()` |
| `renderCalendar()` | Build 7-day Mon–Sun grid; render platform badges + title snippets per day from `_calendarData` |
| `openCalendarModal(day)` | Open add-post modal pre-filled with target day |
| `addToCalendar()` | POST to `/api/social/calendar` with modal form values; reload calendar on success |
| `deleteCalendarEntry(id)` | DELETE `/api/social/calendar/{id}`; reload calendar on success |

### Hashtag Lab
| Function | Description |
|----------|-------------|
| `generateHashtags()` | POST to `/api/social/hashtags` with market + niche; store in `_hashtagData`; call `renderHashtags()` |
| `loadHashtags()` | GET `/api/social/hashtags`; store in `_hashtagData` if present; call `renderHashtags()` |
| `renderHashtags()` | Render core/niche/local/trending hashtag sets; copy-all button per set uses `btn.dataset.text` + addEventListener |

### Repurpose Hub
| Function | Description |
|----------|-------------|
| `runRepurpose()` | POST to `/api/social/repurpose` with URL/transcript + market; call `renderRepurposeOutput()` |
| `renderRepurposeOutput(data)` | Render 5 angle cards with platform badge, angle summary, post text; copy button uses `btn.dataset.text` + addEventListener |

### Utilities
| Function | Description |
|----------|-------------|
| `ssToast(msg, kind)` | Show notification toast (info/success/error) in Social Studio; kind defaults to `'info'` |
| `escHtml(str)` | HTML-encode `& < > "` — used for all dynamic content injected into DOM |

---

## calendar.html — RE Daily Brief generator (2026-06-23)

| Function | Description |
|----------|-------------|
| `openBriefModal()` | Open the 🎙️ RE Daily Brief modal (resets inputs/result/buttons) |
| `closeBriefModal()` | Hide the brief modal |
| `runDailyBrief()` | POST `/api/studio/re-daily-brief` {topic,length_min,add_to_board} → fills editable `#brief-script` + meta; reloads board if added. Also the Regenerate handler. |
| `filmBriefNow()` | Hands the (edited) `#brief-script` to the Studio teleprompter via localStorage `podclick_teleprompter_script`/`_title`, opens `/studio` |
| `copyBrief()` | Copy the script textarea to clipboard |

State: `_briefData` (last generated brief). Button lives in `.head-actions` beside Auto-plan.

### Show schedule (2026-12-08)

| Function | Description |
|----------|-------------|
| `openBriefModal(dateKey?)` | Now takes an optional `YYYY-MM-DD`; sets `#brief-date` (default today) and calls `loadBriefPlan()` |
| `loadBriefPlan()` | GET `/api/calendar/show-schedule?date=` → if a show episode is lined up that day, shows it in `#brief-plan`, sets length to 30, stores `_briefPlan`. Silent when there's no schedule |
| `draftEpisodeFromPost()` | Post modal `#btn-draft-episode` (shown only for podcast posts whose caption has `· Ep N —`): closes the post modal, opens the brief modal on that post's date |
| `shipEpisodeFromPost(force)` | Post modal `#btn-ship-episode` "Ship to Buzzsprout" (same visibility as Draft this episode): POST `/api/daily-show/pickup` `{date, force}` → toast with the release time; on `already`/`stuck` asks confirm() and retries with force |
| `lineUpShowSchedule()` | Header `#btn-line-up-show`: dry-run POST `/api/calendar/import-show-schedule` `{dry_run:true}` → confirm() with the count → real POST → toast, jump `_month`/`_weekStart` to the first new episode, reload |

`runDailyBrief()` now also sends `date` from `#brief-date`.

---

## studio.html — In-studio camera switcher (2026-06-23)

Pick/switch the camera **while in the studio** (not just the pre-studio Device Check) — the
iPhone (Continuity Camera) can be connected mid-session and selected without leaving.

| Function | Description |
|----------|-------------|
| `populateStudioCams()` | `enumerateDevices()` → fills `#studio-cam-select`; flags iPhone/Continuity with 📱, others 📷; marks the live device selected. Called at end of `startCamera()` and `dcEnterStudio()`. |
| `rescanStudioCams()` | 🔄 — re-requests camera permission (so a just-connected iPhone exposes its label), re-enumerates, toasts whether a phone was found + Continuity tips. Wired to `#btn-cam-rescan`. |
| `switchStudioCamera(deviceId)` | Live-swaps the feed: `getUserMedia` on the chosen device (1080p → native-res fallback), stops old tracks, repoints `els.cam.srcObject` + analyser + composite. **Blocks while recording** (toast "Stop the recording first"). If camera was off, this starts it on that device. Wired to `#studio-cam-select` change. |

`_isPhoneCam(label)` = `/iphone|continuity|phone/i`. New els: `studioCamSelect`, `btnCamRescan`
in the transport bar. Recorder reads the canvas composite (which draws `els.cam`), so swapping
`els.cam.srcObject` makes the recorded video follow the new camera automatically.

---

## studio.html — Persistent draft (refresh keeps script cued) (2026-06-23)

| Function | Description |
|----------|-------------|
| `_persistStudio()` | Save `{script, podcastName, topic-title/pillar/market/notes}` → localStorage `podclick_studio_draft`. Fired on `input` to those fields + after `generateScript()`/`loadTodayTopic()`. |
| `_restoreStudio()` | Repopulate empty fields from the saved draft; returns true if a script was restored. |
| `clearStudioDraft()` | Remove the draft — called once a recording is saved (saveAndContinue, `_doPodcastPublishRaw`). |

`checkInboundScript()` now: inbound hand-off wins + persists; else restores the draft so a refresh keeps the script + topic cued.

---

## project.html — Send guest assets (Step 4, 2026-07-03)

Inline guest asset send on the project page (no need to visit the Walk-through).

| Function | Description |
|----------|-------------|
| `buildGuestAssets()` | POST `/api/projects/{id}/guest-assets/build` {name,email} → links guest + builds Drive package; starts `_startAssetsPoll()` |
| `_startAssetsPoll()` | Polls `GET /api/projects/{id}/guest-assets` every 4s (≤3 min) until the package is ready |
| `renderAssetsReview(a)` | Reveals the review card: recipient, Drive link, editable email textarea, Send/Mark/Copy buttons |
| `_dispatchAssets(send)` | Calls `/api/brick/actions/{id}/approve-send` {email_body, send}; send=false marks sent; 409→open `/api/gmail/auth` |
| `_refreshGmailNote()` | GET `/api/gmail/status` → shows connected/not-connected badge |

`showStep4()` prefills the guest name, refreshes Gmail status, and surfaces an already-built package.
Panel markup lives in `#assets-panel` inside `#step4-panel`.

---

## project-editor.html — Transcript editor download buttons (2026-07-20)

Two download links in the editor toolbar (both plain `<a href>`, wired in boot):
- `#download-btn` → `/api/projects/{PID}/source-video?download=1` — the raw current full take (edited cut if one exists), no clips/publishing.
- `#download-final-btn` → `/api/projects/{PID}/download-final` — one full video with the loudness-normalized (`.ship_audio.mp3`, −16 LUFS, in-sync) audio muxed in. First build runs extract+mux server-side (cached by mtime).

`PID = location.pathname.split('/').filter(Boolean)[1]`.

---

## project.html — Send clips to Instagram + TikTok (Step 3, 2026-07-20)

Step 3 (Clips) has a **📲 Send clips to Instagram + TikTok** panel (`#shorts-send-row`).

| Function | Description |
|----------|-------------|
| `sendShortsToSocial()` | POST `/api/projects/{PROJECT_ID}/distribute-shorts` `{platforms:['instagram','tiktok'], max_clips:N}` where N = `#shorts-count` (1–12, default 3). Uploads top clips to GHL → creates IG/TikTok **drafts**. Renders "N drafts created · Open GHL planner →" in `#shorts-send-result`. Wired to `#send-shorts-btn`. |

No public URL needed — the clip is uploaded to GHL's media library server-side. Drafts only; nothing auto-publishes.

---

## AI B-roll button (project.html, Step 1) — 2026-07-28

Purple **🎬 AI Edit — add b-roll** button (`#ai-broll-btn`) with a `#ai-broll-result` status area.
- `startAiBroll()` — `POST /api/projects/{PID}/auto-broll`, then starts polling.
- `_pollAiBroll()` — `GET .../auto-broll` every 5s. On `done`, renders **Preview** + **Download** links
  to `/api/projects/{PID}/broll-video`. On `done_none`/`failed`, shows the message.

The b-roll video is a **separate deliverable** — Ship It and clips still build from the edited cut, not
the b-roll'd file.

---

## REOS SuperApp Concept — standalone prototype (2026-08-22)

The non-production concept lives in `reos-superapp-concept/`. It is served independently with Bun and
does not add a route or modify the PodClick/REOS production frontend.

| Function | Description |
|----------|-------------|
| `showToast(message)` | Displays local interaction feedback without a network request. |
| `renderTruthStrip(facts)` | Rebuilds the focused property truth-health cells from typed demo data. |
| `selectDeal(dealId)` | Switches the focused property, summary, stage, and truth-health state. |
| `setDrawerOpen(open)` | Opens/closes the ATLAS proposed-action review drawer with focus handling. |
| `appendMessage(text, role)` | Safely adds user/ATLAS text nodes to the local demo conversation. |
| `answerAtlas(question)` | Returns a deterministic evidence-aware response for the local prototype. |
| `showView(viewName)` | Switches between the Today command surface and Signal Center. |

Build/serve/check commands and interaction inventory are in `reos-superapp-concept/README.md`.

---

## project-editor.html — Fast-forward + follow highlight + CapCut section cut (2026-09-17)

| Function | Description |
|----------|-------------|
| `setSpeed(r)` | Set `video.playbackRate` from the speed pills (1× / 1.5× / 2× / 3× / 4×); `.spd-b.on` marks active. |
| `tick()` (extended) | On playback, highlights the spoken word AND auto-scrolls `#tx` to keep it centered (`followOn`, only on word change, paused 1.5 s after a manual scroll). Also moves the `#tl-play` playhead. |
| Follow toggle | `#follow-btn` flips `followOn` (🔒 Follow ON/OFF). |
| `markIn()`/`markOut()` | Capture `video.currentTime` as the section In/Out (keys **I** / **O**); `updateSec()` draws `#tl-sel` + readout. |
| `cutSection()` | Strike out every word whose time is inside [In,Out] (transcript updates globally); Apply Edit then re-cuts the video. |
| `renderTimeline()` | Draw red cut-bands (`#tl-cuts`) for contiguous deleted-word runs on the `#tl` timeline. |
| `tlSeek(ev)` | Click the timeline to seek the video. |

The timeline (`#tl`) sits under the video; the Section-cut card holds Mark In / Mark Out / Cut section.

---

## agents.html — The Crew (`/agents`) (shipped 2026-10-02)

> Status: **shipped 2026-10-02.** Source: `AGENTS_HUB_SPEC.md` §3. 

Static page, same three includes as `calendar.html`/`walkthrough.html`: `/podclick-design.css`, `/static/podclick-nav.js?v=…`, `/brick-chat.js`. Design tokens only (no hex values, no new custom properties, no new fonts). Nav gets a `Crew` entry after Walk-through; the `?v=` query must be bumped on every page that loads `podclick-nav.js` (see BUGS_AND_FIXES 2026-06-12).

Layout: category-grouped chip grid (Research, Plan, Create, Publish, Grow; empty categories hidden) with counted headers, plus a right rail holding the Punch list (jobs in `needs_approval`) and Work orders (latest 15 jobs). A right-side drawer has two modes: Run mode (needs-checklist, generated run form, cost line, recent jobs, "Wraps:" footer) and Job mode (status, steps, warnings, outputs by kind, footer actions by status). Mobile (<760px): single column, drawer becomes a full-screen sheet.

### agents.html — JS functions (names fixed by spec; planned, wave 2)

| Function | Description |
|----------|-------------|
| `loadCrew()` | GET `/api/agents`; render grid, Permit/Foundation badges, skeleton and error states |
| `renderCategory(cat)` | Group header with count, then its chips |
| `renderChip(agent)` | Chip with status dot (ready / needs setup / not built) and running ring |
| `openAgentDrawer(agentId)` | Run mode: needs-checklist, `buildRunForm(fields)`, cost line, recent jobs |
| `buildRunForm(fields)` | Generate inputs by `FieldSpec.type` (text, textarea, number, select, multiselect, checkbox, date, project, job_ref, persona, files) |
| `readRunForm()` | Collect and validate form values client-side |
| `uploadAgentFiles(input)` | XHR POST to `/api/agents/uploads` with per-file progress; returns upload ids |
| `submitRun(agentId)` | POST run; map 400/409/422/423 to drawer states; on 202 call `openJobDrawer(jobId)` |
| `openJobDrawer(jobId)` | Job mode shell |
| `renderJob(job)` | Render status header, `renderSteps`, warnings, `renderOutputs` (by kind), footer actions |
| `pollJob(jobId)` | GET `/api/agents/jobs/{id}` every 2 s for 60 s then every 5 s; 3-strike reconnect; stops on terminal state or drawer close |
| `approveJob(jobId)` | POST approve (with edits); check the HTTP result before claiming success |
| `rejectJob(jobId)` | POST reject; check the HTTP result |
| `cancelJob(jobId)` | POST cancel; check the HTTP result |
| `loadPunchList()` | Rail: jobs with `status=needs_approval`; independent error state |
| `loadWorkOrders(filter)` | Rail: latest 15 jobs; filters All / On site / Built / Stalled; independent error state |
| `handOff(fromJob, toAgentId)` | Open the target agent's drawer with `job_ref` pre-filled |
| `crewToast(msg, kind)` | Toast, same pattern as `ysToast`/`ssToast` |
| `escHtml(s)` | Shared escaping for every dynamic string |

Encoding rule reminder: text-output Copy buttons use `btn.dataset.text` + `addEventListener` (see "Encoding Conventions" above); never `JSON.stringify` inside `onclick`. Rail polling runs every 10 s only while a job is running and the tab is visible.

Planned review gates (lane B): `rg -n '#[0-9a-fA-F]{3,8}\b' frontend/agents.html` returns nothing outside comments; `rg -ni 'ai-powered|leverage|unlock|synergy|settings|dashboard|workflow' frontend/agents.html` returns nothing user-visible.
- `window.PodClickUpload.open()` (static/podclick-nav.js): opens file picker + dialog, POSTs `/api/projects/from-upload`, redirects to `/project/{id}`. Any element with `[data-pc-upload]` triggers it. Nav group "Grow" lists Scout and Crew (`/agents`, "soon" badge).

## October 3 — one front door (entry-point dedupe)

| Path | Behavior |
|---|---|
| `/` | 302 to `/projects` (Job Site). Brand links, OAuth success pages and the YouTube channel picker now link to `/projects` |
| `/legacy/episode-builder` | Serves `frontend/index.html` unchanged: the legacy Episode builder (sponsors, guests, release queue) on `/api/process`. A banner at the top links to the Job Site. Its two WebSockets (`/ws/{job}`, `/ws/clip/{job}`) now pick `wss:` on HTTPS pages via `location.protocol` |
| `/editor/{id}` | 302 to `/studio`. `frontend/editor.html` (Phase 0 stub) is deleted. The real transcript editor is `/project/{id}/edit` |

`studio.html`'s legacy clip publish (`/api/clip`) now redirects to `/legacy/episode-builder`, where legacy clips are listed. Pinned by `tests/test_entry_points.py`, including a guard that no `frontend/*.html` or `main.py` line links to `href="/"`.


## October 4 — calendar.html redesign (Content Board)

Month / Week / List views with a month-navigation header, bucket filter chips, status-at-a-glance post chips, and a New draft modal. All earlier element IDs and functions are unchanged. Posts are grouped by the viewer's local day (not UTC). Only draft and scheduled posts are draggable, matching what `PATCH /api/calendar/posts/{id}` allows. Below 768px the month grid becomes an agenda list of days that have posts.

| New function | Purpose |
|---|---|
| `navStep(dir)` / `navToday()` | Move the visible range by one month/week or jump to today; requests `/api/calendar?from_date=&to_date=` for full weeks |
| `toggleBucket(bucket)` / `resetBuckets()` | Bucket filter chips (viral, brand, personal, conversion, podcast); counts reflect the visible range |
| `openDayInList(dateKey)` | The "+N more" target: switch to List view scrolled to and briefly highlighting that day |
| `quickPublish(postId)` | List-view Publish; opens the post instead when it has no platform variants yet |
| `openNewDraft(dateKey)` / `submitNewDraft()` / `updateDraftCount()` | New draft modal; POSTs `/api/calendar/posts` `{content, platform?, date?}` with a timezone-qualified date |
| `renderTimeline(post)` | Draft > Scheduled > Publishing > Published status timeline in the post modal |
| `renderAgenda(posts)` | Phone (<768px) agenda list |

Status chips: draft = dashed outline, scheduled = clock, publishing = animated ring, published = check, failed = red alert. Posts with no bucket (new drafts) get a neutral border and are not counted in any chip. Pinned by `tests/test_calendar_page.py`.
