# PodClick API Reference

## Deployment perimeter and billing — September 25 SaaS follow-up

`main:app` wraps all HTTP and WebSocket routes in `DeploymentBoundary`. Default/unknown modes return 503 for private HTTP and close WebSockets with 1008. `PODCLICK_DEPLOYMENT_MODE=local` permits only loopback socket clients with an exact local authority and matching port; forwarding headers and cross-origin browser writes are rejected. Uvicorn must use `--no-proxy-headers`. Local mode must never be exposed through a reverse proxy. Owner publishing jobs are skipped outside explicit local mode.

Minimal GET/HEAD `/health` is public. Only exact POST `/api/billing/webhook` reaches the application from a locked deployment, and then requires Stripe signature verification. No customer authentication or multi-tenant access is implied by this perimeter.

| Method / path | Contract |
|---|---|
| GET `/billing` | Honest local setup page; no payment controls or unverified subscription claim |
| GET `/api/billing/plans` | `{configured, plans: [plan-key], checkout_requires_sign_in: true}`; perimeter still applies |
| GET `/api/billing/status` | Verified membership required; returns plan/status/entitlement/period/cancellation/management ability |
| POST `/api/billing/checkout` | Verified owner + exact configured Origin + JSON `{plan: key}`; returns a Stripe Checkout URL |
| POST `/api/billing/portal` | Verified owner + same-origin JSON `{}`; returns customer portal URL from server-owned customer association |
| POST `/api/billing/webhook` | Exact raw body, maximum 1 MiB, Stripe-Signature verified with five-minute tolerance; atomic event receipt and refreshed subscription state |

**Not live:** the default principal dependency returns 401. Customer sign-in/tenant provisioning and application-wide paid-feature enforcement must be completed before injecting a verified adapter. Do not trust request headers, checkout redirects, or `get_current_location_id()` as identity/payment proof.

Configuration: `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, approved `STRIPE_PRICE_IDS` JSON mapping, and `PODCLICK_PUBLIC_URL` (HTTPS for live). `STRIPE_API_VERSION` defaults to `2025-02-24.acacia`. No prices, trial terms, or actual accounts are invented. Keys never go to the browser. Migration `b6e4d9f7a210` creates `billing_accounts` and `stripe_event_receipts`; SQL was generated offline, not applied to the live database.

Webhook events: `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `customer.subscription.created`, `.updated`, `.deleted`, `.paused`, `.resumed`, `invoice.paid`, and `invoice.payment_failed`. Out-of-order delivery refreshes provider state under a workspace transaction lock. Unknown customers are ignored, not provisioned from event metadata. Test events cannot grant live entitlements. Unconfirmed checkout attempts older than 23 hours require manual reconciliation rather than risking duplicate subscriptions.

## Podcast autopilot — 2026-09-25

All endpoints below are under `/api/projects/{project_id}/autopilot`. The response envelope is `{project_id, plan, readiness: {ready, checks, blockers}, available_destinations}`. Readiness is derived from the project, local media, connection configuration, and existing release ownership. A configured connection does not guarantee its token will remain valid; provider failures appear in action outcomes.

| Method / suffix | Purpose |
|---|---|
| GET | Read current plan, readiness, activity, and destination configuration |
| POST `/preflight` | Check an optional candidate plan without saving or publishing |
| PUT | Save `{mode: "review" or "automatic", destinations: ["buzzsprout", "youtube"], scheduled_at: timezone-aware ISO}`; selections must be explicit and time must be future |
| POST `/run` | Approve a saved plan with `{approve: true}`; the worker performs preparation and waits until due to publish |
| POST `/pause` | Persist a pause; already-running provider requests may finish, subsequent actions stop |
| POST `/resume` | Resume safe pending actions; publication can occur on the next check if already due |
| POST `/cancel` | Stop future actions and retain provider receipts/private uploads |

Review plans wait for approval. Automatic plans continuously recheck readiness, upload selected destinations privately, then publish at or after the selected time while the server is running. Plans live at `data/podcast_autopilot/<project UUID>.json` with atomic replacement, process locks, and independent pause/cancel control files. The worker checks every 30 seconds and processes up to two projects concurrently. `PODCLICK_AUTOMATION_DISABLED=1` prevents automatic execution for previews.

Each destination has upload/publish actions with status, attempts, provider receipt, timestamps, errors, and bounded retries. Interrupted or uncertain uploads require provider reconciliation instead of blind re-upload. Changed content after private preparation blocks release; review approval cannot bypass this. Started plans cannot replace uploaded assets. Existing/manual release owners block a competing autopilot plan. Shorts, social posts, and guest email retain their existing independent controls; autopilot does not send guest messages.

Legacy future YouTube releases now upload privately with `publishAt`; rescheduling updates only a private scheduled video and preserves public visibility. Reschedule warnings are returned as `distribution_warnings` and included in the response message. An explicitly empty social-platform selection remains empty.

## Release queue recovery — 2026-09-25

`GET /api/queue` now includes `attempts` and `next_attempt_at` (Unix seconds) for each release. Retryable provider failures remain `scheduled` while awaiting their next attempt; permanent failures and exhausted retries become `failed`. Existing failed entries are not silently re-enabled.

`POST /api/queue/{entry_id}/publish` uses the same atomic in-process claim as the background scheduler. It is idempotent for a published entry, returns 409 for an in-flight release, 404 for a missing entry, and 502 for provider failure (with the resulting queue status). An explicit retry of a failed entry starts a new bounded attempt cycle. Deleting an in-flight entry returns 409; rescheduling accepts pending or failed entries and resets their retry state.

The legacy queue uses a single scheduler process. Writes replace the JSON file atomically, interrupted publication is recovered on startup, and duplicate queue submissions for the same Buzzsprout episode reuse the existing entry. The provider release operation is an idempotent visibility PATCH. `PODCLICK_AUTOMATION_DISABLED=1` disables automatic scheduler dispatch for previews.
> Last updated: 2026-05-28 | Server: http://localhost:8765 | Update on new routes.

## Core Podcast Pipeline

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/process` | Ingest audio file → start transcription + processing job |
| POST | `/api/retry/{old_job_id}` | Retry failed job |
| GET | `/api/status` | Server health + job queue stats |
| GET | `/api/jobs/{job_id}` | Poll job status + result |
| POST | `/api/upload` | Upload audio file |
| POST | `/api/automation/ingest` | Webhook ingest for automated pipelines |

## Content Schedule & Queue

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/schedule` | Save/update content schedule |
| GET | `/api/queue` | List scheduled content queue |
| DELETE | `/api/queue/{entry_id}` | Remove queue entry |
| PATCH | `/api/queue/{entry_id}` | Update queue entry |
| POST | `/api/queue/{entry_id}/publish` | Publish queue entry |
| POST | `/api/mark_published` | Mark episode as published |

## Episodes & Library

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/episodes` | List all episodes |
| PATCH | `/api/episodes/{job_id}` | Update episode metadata |
| DELETE | `/api/episodes/{job_id}` | Remove episode |
| GET | `/api/library` | List library items |
| POST | `/api/library` | Add library item |
| DELETE | `/api/library/{item_id}` | Remove library item |
| GET | `/api/library/{item_id}/file` | Download library file |

## Timestamps & Transcriptions

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/timestamps/{job_id}` | Generate/save chapter timestamps |
| GET | `/api/transcriptions` | List all transcriptions |
| GET | `/api/transcriptions/{tx_id}` | Get transcription |
| DELETE | `/api/transcriptions/{tx_id}` | Delete transcription |
| PATCH | `/api/transcriptions/{tx_id}` | Update transcription |
| GET | `/api/transcriptions/{tx_id}/export` | Export transcription |
| POST | `/api/transcribe` | Start transcription job |

## Profiles, Sponsors, Guests

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/profiles` | List show profiles |
| POST | `/api/profiles` | Create profile |
| PUT | `/api/profiles/{profile_id}` | Update profile |
| DELETE | `/api/profiles/{profile_id}` | Delete profile |
| POST | `/api/profiles/{profile_id}/activate` | Set active profile |
| GET | `/api/sponsors` | List sponsors |
| POST | `/api/sponsors` | Add sponsor |
| PUT | `/api/sponsors/{sponsor_id}` | Update sponsor |
| DELETE | `/api/sponsors/{sponsor_id}` | Delete sponsor |
| POST | `/api/sponsors/{sponsor_id}/log_episode` | Log sponsor episode use |
| GET | `/api/sponsors/{sponsor_id}/outreach` | Sponsor outreach data |
| POST | `/api/guests/extract` | Extract guest info from URL |
| GET | `/api/guests` | List guests |
| POST | `/api/guests` | Add guest |
| PUT | `/api/guests/{guest_id}` | Update guest |
| DELETE | `/api/guests/{guest_id}` | Delete guest |
| GET | `/api/guests/{guest_id}/asset_email` | Get guest asset email |

## Clips

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/clip` | Create clip from episode |
| GET | `/api/clip/{job_id}` | Poll clip job status |
| POST | `/api/clip/{job_id}/post` | Post clip to social |
| GET | `/api/clip/{job_id}/video/{clip_index}` | Stream clip MP4 for in-browser preview |
| GET | `/api/clips` | List all clips |

## Platform Auth

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/tiktok/auth` | Start TikTok OAuth |
| GET | `/api/tiktok/callback` | TikTok OAuth callback |
| GET | `/api/tiktok/status` | TikTok connection status |
| POST | `/api/tiktok/disconnect` | Clear TikTok tokens from .env |
| POST | `/api/screen-record/convert` | Convert WebM screen recording to MP4 via ffmpeg |
| GET | `/api/youtube/status` | YouTube connection status |
| GET | `/api/youtube/auth` | Start YouTube OAuth |
| GET | `/api/youtube/callback` | YouTube OAuth callback |
| POST | `/api/youtube/disconnect` | Disconnect YouTube account |
| POST | `/api/youtube/upload` | Upload video to YouTube |
| GET | `/api/drive/status` | Google Drive connection status (`{configured, authorized, email, auth_url}`) |
| GET | `/api/drive/auth` | Start Drive OAuth — redirects to Google consent (reuses YouTube OAuth client, scope `drive`) |
| GET | `/api/drive/callback` | Drive OAuth callback — exchanges code, stores `data/drive_token.json` |
| POST | `/api/drive/disconnect` | Remove the stored Drive OAuth token |
| POST | `/api/drive/create_folder` | Create Drive folder |
| GET | `/api/gmail/status` | Gmail send-as status (`{configured, authorized, email, auth_url}`) |
| GET | `/api/gmail/auth` | Start Gmail OAuth — Google consent (reuses YouTube OAuth client, scope `gmail.send` + `userinfo.email`) |
| GET | `/api/gmail/callback` | Gmail OAuth callback — exchanges code, stores `data/gmail_token.json` |
| POST | `/api/gmail/disconnect` | Remove the stored Gmail OAuth token |

## Click Studio (YouTube Intelligence)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/yt/competitor-spy` | Start Market Scout analysis job |
| GET | `/api/yt/competitor-spy/{job_id}` | Poll Market Scout job |
| POST | `/api/yt/scout-remix` | Rewrite Scout video concept in user's voice (Foundation-powered — ONLY LLM call in Scout) |
| POST | `/api/yt/script` | Generate YouTube video script |
| POST | `/api/yt/script-formula` | **Script Lab** — hook/CTA/outline/end/ideas |
| POST | `/api/yt/seo-package` | Generate title/description/tags |
| POST | `/api/yt/content-calendar` | Generate Trend Radar topic calendar |
| POST | `/api/yt/adapt-concept` | Remix concept for local market |
| POST | `/api/yt/video-advisor` | AI video strategy advice |
| POST | `/api/yt/scheduler/save` | Save content schedule |
| GET | `/api/yt/scheduler` | Load content schedule |
| POST | `/api/yt/pillar-plan` | Generate pillar content plan |
| GET | `/api/yt/ai-persona` | List AI Persona thumbnail photos |
| POST | `/api/yt/ai-persona/photos` | Upload AI Persona headshots/body shots |
| DELETE | `/api/yt/ai-persona/photos/{photo_id}` | Delete AI Persona photo |
| GET | `/api/yt/ai-persona/photos/{photo_id}` | Serve AI Persona image |
| POST | `/api/yt/cover-forge` | Generate thumbnail variants, image prompts, and quality checks |
| POST | `/api/yt/repurpose` | Repurpose video for Shorts/IG/TikTok/Blog |
| POST | `/api/yt/lead-page` | Generate lead page copy |

## Recording Studio

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/studio/today-topic` | Get today's shoot topic from schedule |
| POST | `/api/studio/generate-script` | GPT-4o script from topic/pillar/market |
| POST | `/api/studio/publish/telegram` | Send studio recording blob directly to Telegram |
| POST | `/api/studio/publish/youtube` | Upload studio recording blob directly to YouTube |
| POST | `/api/studio/social-posts` | GPT-4o social posts for LinkedIn/Facebook/Instagram/X |
| POST | `/api/studio/show-notes` | GPT-4o Buzzsprout-ready show notes |

---

## Key Endpoint Shapes

### POST /api/yt/competitor-spy
```json
Request:  { "city": "Springfield MO", "audience": "home sellers" }
Response: { "job_id": "uuid", "status": "running" }
Poll:     GET /api/yt/competitor-spy/{job_id}
Poll response includes: status, step, step_statuses{}, result{}
```

### GET /api/yt/competitor-spy/{job_id} — result shape
```json
{
  "status": "complete",
  "step_statuses": { "scanning_market": {"status":"completed","error":null}, ... },
  "result": {
    "market_demand": "...", "best_format": "...", "opportunity_gap": "...",
    "content_ideas": [...], "viral_outliers": [...],
    "top_videos_ranked": [{
      "title","channel","views","likes","comments","thumbnail","url","video_id","duration","published_at",
      "channel_id","channel_url","channel_thumbnail","subs",
      "viral_multiplier",
      "score",    // float: views / subs — YouTube Data API deterministic math, zero LLM
      "popular"   // bool: score >= VIRALITY_POPULAR_THRESHOLD (1.5)
    }],
    "top_channels": [...], "hot_searches": [...], "market_standards": [...]
  }
}
```

### POST /api/yt/scout-remix
```json
Request:  { "title": "...", "channel": "...", "views": 123456, "score": 4.2, "popular": true, "market": "Springfield MO" }
Response: { "hook": "...", "concept": "...", "angle": "...", "cta": "..." }
Errors:   422 { "error": "...", "foundation_not_ready": true } — Foundation gate failed (< 5 samples)
Notes:
  The ONLY LLM call in Scout. All virality numbers in the request come from YouTube Data API
  deterministic math — no LLM ever generates a view count, sub count, or score.
  Routes through get_brand_context(task_type='scout_remix_script') → Foundation voice samples.
  Uses claude-sonnet-4-5. Returns structured JSON with hook/concept/angle/cta.
```

### POST /api/yt/script-formula (Script Lab)
```json
Request:  { "topic": "...", "city": "...", "audience": "...", "pillar": "..." }
Response: { "hook": "...", "early_cta": "...", "body_outline": [...], "body_sections": [...], "end_screen": "...", "full_script": "...", "next_video_ideas": [...] }
```

### POST /api/studio/generate-script
```json
Request:  { "topic": "...", "pillar": "...", "market": "...", "notes": "..." }
Response: { "script": "PART 1 — HOOK\n...", "title": "...", "hook_line": "..." }
```

### GET /api/studio/today-topic
```json
Response: { "topic": "..." | null, "pillar": "..." | null, "message": "...", "market": "..." }
```

### POST /api/studio/publish/youtube
```
Request:  multipart/form-data — video (blob, required), title (str, required), description (str, optional), privacy (str, optional, default "private")
Response: { "ok": true, "video_id": "...", "url": "https://www.youtube.com/watch?v=..." }
Error:    400 if YouTube not connected or missing title | 502 on upload failure
```

### POST /api/studio/social-posts
```json
Request:  { "title": "...", "hook_line": "...", "topic": "...", "pillar": "...", "market": "...", "episode_url": "..." }
Response: { "linkedin": "...", "facebook": "...", "instagram": "...", "x": "..." }
Notes:    At least one of title or topic required. Uses GPT-4o with JSON mode.
          LinkedIn: 150-200 words professional. Facebook: 100-150 words community.
          Instagram: 3 punchy lines + 5 hashtags. X: under 280 chars.
```

### POST /api/studio/show-notes
```json
Request:  { "title": "...", "hook_line": "...", "topic": "...", "pillar": "...", "market": "...", "script": "..." }
Response: { "show_notes": "## Episode Summary\n...\n## Key Takeaways\n- ...\n## Call to Action\n..." }
Notes:    All fields optional. Provide script to extract real talking points. Returns clean markdown.
```

### Scheduler Payload Shape
```json
{
  "schedule": [{ "day": "Mon", "time": "09:00", "channel": "Success Agent" }],
  "topics": [{ "title": "...", "pillar": "Relocation", "market": "...", "notes": "..." }],
  "market": "Springfield, MO"
}
```

---

## Social Studio

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/social-studio` | Serve social-studio.html frontend page |
| GET | `/api/social/hashtags` | Load saved hashtag sets |
| POST | `/api/social/hashtags` | Generate + save 4 hashtag sets (core/niche/local/trending) |
| POST | `/api/social/forge` | Generate 4-platform social posts (idea/episode/template mode) |
| GET | `/api/social/calendar` | Load calendar entries |
| POST | `/api/social/calendar` | Add calendar entry |
| DELETE | `/api/social/calendar/{entry_id}` | Remove calendar entry |
| POST | `/api/social/repurpose` | Extract 5 post angles from URL or transcript |
| GET | `/api/social/connections` | All platform connection statuses (FB, IG, LI, TikTok) |
| GET | `/api/social/meta/status` | Meta (Facebook + Instagram) connection status |
| GET | `/api/social/meta/auth` | Start Meta OAuth flow |
| GET | `/api/social/meta/callback` | Meta OAuth callback |
| POST | `/api/social/meta/select-page` | Set active Facebook page for publishing |
| POST | `/api/social/meta/disconnect` | Disconnect Meta account |
| POST | `/api/social/publish/facebook` | Publish text post to selected Facebook Page |
| POST | `/api/social/publish/instagram` | Instagram caption copy (image required for direct post) |
| GET | `/api/social/linkedin/status` | LinkedIn connection status |
| GET | `/api/social/linkedin/auth` | Start LinkedIn OAuth flow |
| GET | `/api/social/linkedin/callback` | LinkedIn OAuth callback |
| POST | `/api/social/linkedin/disconnect` | Disconnect LinkedIn account |
| POST | `/api/social/publish/linkedin` | Publish text post to LinkedIn profile |

### POST /api/social/forge
```json
Request:  { "mode": "idea|episode|template", "topic": "...", "title": "...", "hook_line": "...", "market": "...", "template": "Just Listed|Market Update|Client Win|Hot Take|Tip of the Week", "extra": {} }
Response: { "linkedin": "...", "facebook": "...", "instagram": "...", "x": "...", "tiktok": "...", "_foundation_thin": false, "_sample_count": 12 }
Errors:   422 { "error": "foundation_not_ready: ...", "foundation_not_ready": true } — Foundation gate failed (< 5 samples)
Notes:
  Foundation-powered — calls assert_foundation_ready() then get_brand_context() before any LLM work.
  Uses claude-sonnet-4-5 with Foundation voice samples as few-shot examples in system prompt.
  brand_data field is REMOVED — voice context now comes exclusively from Foundation.
  All content is Fair Housing compliant.
  _foundation_thin = true when sample_count is 5–14 (thin tier, non-blocking).
```

### POST /api/social/hashtags
```json
Request:  { "market": "Springfield, MO", "niche_input": "First-time buyers" }
Response: { "core": [...10], "niche": [...10], "local": [...10], "trending": [...5], "market": "...", "niche_input": "..." }
Notes:    Persists to data/social_hashtags.json. GET /api/social/hashtags returns saved sets.
```

### POST /api/social/calendar
```json
Request:  { "day": "Mon", "platform": "linkedin|facebook|instagram|x|all", "title": "...", "content": "...", "date": "YYYY-MM-DD" }
Response: { "ok": true, "id": "uuid" }
```

### POST /api/social/repurpose
```json
Request:  { "url": "https://youtube.com/watch?v=...", "transcript": "...", "market": "...", "brand_data": {} }
Response: { "angles": [ { "angle": "...", "platform": "linkedin|facebook|instagram|x", "post": "..." } ] }
Notes:    angles array has 5 items. At least one of url or transcript required.
```

---

## Social Publishing — GHL (Phase 2A)

All GHL API calls are exclusively in `services/ghl_adapter.py`. No other file may call `services.leadconnectorhq.com`.

### `GHLAdapter.update_post(location_id, post_id, status=, scheduled_at=, caption=)`

The only way to modify an existing planner post — `publish()` and `schedule()` both CREATE, so using
them on an already-drafted clip duplicates it. `PUT /social-media-posting/{locationId}/posts/{postId}`.

- **Read-modify-write.** GHL's PUT *replaces* the post. Fields are carried forward from `get_post()`
  over a `_UPDATABLE_FIELDS` whitelist; omitting them wipes media/caption/`tiktokPostDetails`, and
  echoing the GET verbatim fails because server-owned keys (`_id`, `insights`, `createdAt`,
  `previewLink`, `locationId`, `deleted`) are rejected as unknown properties.
- **`scheduled_at` must be an ISO-8601 UTC instant.** The request key GHL wants is `scheduleDate`;
  it reports the value back as **`displayDate`**. Verify a schedule by reading `displayDate` — a 2xx
  alone does not prove the time took.
- **Media type must be MIME on PUT** (`video/mp4`), though POST and GET both use the bare `video`.
  `_to_mime_media()` handles the translation from the URL extension. The `media` key is mandatory.
- Only drafts and scheduled posts can be updated.

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/social/ghl/accounts` | List connected GHL social accounts via GHLAdapter |
| POST | `/api/social/ghl/publish` | Publish/schedule single-platform post via GHLAdapter — writes PostAttempt audit record |
| POST | `/api/social/ghl/publish/multi` | Multi-platform publish with stagger via Arq queue |

### POST /api/social/ghl/publish
```json
Request:  { "platform": "linkedin", "content": "...", "account_id": "ghl_acct_id", "scheduled_at": "2026-05-26T09:00:00Z", "media_urls": [] }
Response: { "ok": true, "post_id": "ghl_post_id", "status": "published|scheduled", "attempt_id": "uuid" }
Errors:   400 — non-retryable GHL error (400/422) | 401 — token expired | 500 — provider/network error
Notes:    Creates Post + PostVariant + PostAttempt records in DB.
          Lifecycle events in logs: [publish.requested] [publish.attempted] [publish.completed] [publish.failed]
```

### POST /api/social/ghl/publish/multi
```json
Request:  {
  "variants": [
    { "platform": "linkedin", "content": "...", "account_id": "..." },
    { "platform": "facebook", "content": "...", "account_id": "..." }
  ],
  "scheduled_at": "2026-05-26T09:00:00Z"  // optional
}
Response: { "enqueued": [ { "platform", "attempt_id", "stagger_offset_s" } ], "post_id": "uuid" }
Notes:
  Stagger offsets (SOW section 8 Layer 1):
    linkedin +0s | x +60s | facebook +120s | instagram +180s | tiktok +240s | youtube +300s | gmb +360s
  Layer 3: deterministic jitter when scheduled_at is on :00/:15/:30/:45 of the hour.
  Layer 2: global concurrency cap of 8 enforced by Arq WorkerSettings.max_jobs.
  Jobs enqueued to Arq worker — start worker with: venv/bin/python -m arq workers.publish_worker.WorkerSettings
  Retry policy: 401→refresh+retry 1x | 429→exponential 30s 4 retries | 5xx→exponential 30s 4 retries
               400→no retry (surface as [publish.failed]) | network→10s 4 retries
```

### Workers

Start the publish worker (separate process):

```bash
venv/bin/python -m arq workers.publish_worker.WorkerSettings
```

Worker files:
- `workers/publish_worker.py` — WorkerSettings, max_jobs=8, Redis TLS (Upstash)
- `workers/publish_jobs.py` — `publish_variant` job + `verify_attempt` job (runs 5min after publish)

---

## Foundation

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/foundation` | Serve foundation.html frontend page |
| POST | `/api/foundation/ingest` | Ingest a voice sample (text + source) → embed + store in voice_samples |
| GET | `/api/foundation/status` | Foundation readiness: sample_count, has_blueprint, is_ready, latest_score |
| GET | `/api/foundation/score` | Latest foundation score + computed_at |
| GET | `/api/foundation/samples` | Paginated list of voice samples (no vectors, similarity=0.0) |

## Blueprint

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/blueprint` | Serve blueprint.html frontend page |
| POST | `/api/blueprint/auto-generate` | Analyse Foundation samples → UPSERT Blueprint draft |

### POST /api/blueprint/auto-generate
```json
Request:  {} (no body — uses TITAN_LOCATION_ID + ANTHROPIC_API_KEY from env)
Response: {
  "tone": ["direct","warm","no-fluff"],
  "cadence": "Short punchy sentences. Pauses for emphasis.",
  "pov": "first-person",
  "humor_level": "dry, sparingly",
  "vocabulary_yes": ["let's get into it","no fluff","here's the deal"],
  "vocabulary_no": [],
  "audience_primary": "First-time home sellers in Springfield MO",
  "audience_pain_points": ["don't know where to start","scared of lowball offers"],
  "pillars": [{"name":"Education","weight":0.4,"examples":["..."]}, ...],
  "_already_existed": false,
  "_sample_count": 12
}
Errors:
  422 — "foundation_not_ready: Need at least 5 voice samples …" (gate failure)
  500 — "ANTHROPIC_API_KEY not configured" or LLM returned invalid JSON
Notes:
  Precondition: >= 5 non-excluded voice samples in Foundation.
  Uses claude-sonnet-4-5 at temperature=0.3, max_tokens=2000.
  UPSERTs directly to blueprints table on success — caller reviews draft in UI.
  Does NOT ingest anything into voice_samples.
  _already_existed = true means a populated Blueprint was overwritten — frontend shows confirm dialog.
```

### POST /api/foundation/ingest
```json
Request:  { "text": "...", "source": "social_approved|social_edited|written_from_scratch|historical|brand_studio|podcast", "platform": "linkedin|...", "topic": "...", "bucket": "viral|brand|personal|conversion", "weight": 1.0, "edit_distance": null }
Response: { "sample_id": "uuid", "chunks_created": 1, "embedding_dims": 1536 }
Notes:    source is required and must be one of the 6 allowed values. Returns 422 on invalid source.
```

### GET /api/foundation/status
```json
Response: { "location_id": "...", "sample_count": 12, "latest_score": 0.74, "computed_at": "2026-05-24T...", "has_blueprint": true, "is_ready": true }
Notes:    is_ready = sample_count >= 5 AND has_blueprint. Tier thresholds: not_ready (0-4), thin (5-14), solid (15-49), deep (50+).
```

### POST /api/foundation/transcribe-and-ingest
```
Request:  multipart/form-data — audio (UploadFile, required), single_speaker (str, default "true")
Response: { "sample_id": "uuid", "chunks_created": 1, "embedding_dims": 1536, "transcript_preview": "First 300 chars...", "multi_speaker_warning": false }
Notes:    Transcribes via OpenAI Whisper (whisper-1). Ingests transcript as source="podcast", weight=1.2.
          25 MB hard limit per file. Supported formats: mp3, mp4, m4a, wav, webm, ogg, flac, mov, mpeg.
          single_speaker="false" (or "0"/"no") sets multi_speaker_warning=true in response (ingest still proceeds).
          Returns 422 if no speech detected.
```

---

## Brand Studio

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/brand-studio` | Serve brand-studio.html frontend page |
| POST | `/api/brand/profile-audit` | Score existing profile URL/bio — Brand Score + 5 axes + bio rewrite |
| POST | `/api/brand/voice-brain` | Extract voice fingerprint from content URLs or transcript text |
| POST | `/api/brand/voice-capture` | Transcribe mic recording (Whisper) + extract voice fingerprint |
| POST | `/api/brand/intake` | Generate complete brand brief (accepts optional voice_fingerprint) |
| POST | `/api/brand/bio-pack` | Generate platform-optimized bios + headshot prompt |
| POST | `/api/brand/content-plan` | Generate 12-month content plan |
| POST | `/api/brand/conversion` | Generate lead magnet, VSL script, and email sequence |

### POST /api/brand/profile-audit
```json
Request:  { "url": "...", "platform": "linkedin|youtube|instagram|manual", "bio_text": "..." }
Response: { "brand_score": 72, "axes": { "clarity": 16, "niche_authority": 14, "consistency": 15, "cta_strength": 12, "visual_identity": 15 }, "strengths": ["...","...","..."], "gaps": ["...","...","..."], "bio_rewrite": "...", "scraped_ok": true }
Notes:    All fields optional. If URL scraping fails, returns error:"manual_required" — instruct user to paste bio_text.
          Axes each scored 1-20. brand_score is overall 1-100.
```

### POST /api/brand/voice-brain
```json
Request:  { "urls": ["https://youtube.com/watch?v=..."], "transcripts": ["paste transcript here"] }
Response: { "voice_fingerprint": { "vocabulary": [...], "energy_level": "...", "signature_phrases": [...], "topics": [...], "communication_style": "...", "system_prompt_fragment": "Write in the voice of someone who: ..." } }
Notes:    At least one of urls or transcripts required. YouTube URLs use existing _yt_get() helper.
          voice_fingerprint.system_prompt_fragment is injected into /api/brand/intake system prompt when passed.
```

### POST /api/brand/voice-capture
```
Request:  multipart/form-data — audio (blob, required, webm/opus from MediaRecorder)
Response: { "transcript": "...", "voice_fingerprint": { ...same shape as voice-brain... } }
Notes:    Transcribes via OpenAI Whisper (whisper-1). Returns both transcript and fingerprint.
          Frontend uses 3-question interview flow before calling this endpoint.
```

### POST /api/brand/intake
```json
Request (all optional):
{
  "name": "...", "market": "...", "niche": "...", "price_range": "...", "years": "...",
  "brokerage": "...", "tone": "...", "personality": "...", "style": "...", "mood": "...",
  "differentiator": "...", "platform": "...", "frequency": "..."
}
Response:
{
  "value_prop": "I help [who] [outcome] without [obstacle]",
  "ica_description": "...",
  "pain_points": ["...", "...", "...", "...", "..."],
  "brand_voice_guide": "...",
  "color_direction": "...",
  "typography_direction": "...",
  "content_pillars": ["...", "...", "...", "..."],
  "thumbnail_formula": "...",
  "bio_one_liner": "...",
  "brand_brief_markdown": "# Brand Brief\n..."
}
```

### POST /api/brand/bio-pack
```json
Request:  { "brand_data": { ...brand_intake_response... } }
Response:
{
  "instagram": "...",
  "linkedin": "...",
  "youtube": "...",
  "facebook": "...",
  "google_business": "...",
  "headshot_prompt": "...",
  "consistency_checklist": ["...", "...", "...", "...", "...", "...", "...", "..."]
}
```

### POST /api/brand/content-plan
```json
Request:  { "brand_data": { ...brand_intake_response... } }
Response:
{
  "months": [
    {
      "month": "January",
      "theme": "...",
      "topics": [
        { "title": "...", "pillar": "...", "hook": "...", "format": "Short-form|YouTube|Both" }
      ]
    }
  ]
}
Notes: Returns 12 month objects, each with 4 topics.
```

### POST /api/brand/conversion
```json
Request:  { "brand_data": { ...brand_intake_response... } }
Response:
{
  "lead_magnet_title": "...",
  "lead_magnet_outline": ["...", "...", "..."],
  "vsl_script": "## HOOK\n...\n## PROBLEM\n...\n## AGITATE\n...\n## SOLUTION\n...\n## PROOF\n...\n## CTA\n...",
  "emails": [
    { "subject": "...", "body": "..." }
  ]
}
Notes: emails array has 5 items — Welcome, Value, Story, Objection, CTA sequence.
```

---

## Content Board — 30-Day Calendar (Phase 2B)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/calendar` | Serve the 30-Day Content Board page (frontend/calendar.html) |
| GET | `/api/calendar` | List posts in a date range (default today → +30 days) |
| POST | `/api/calendar/auto-plan` | Auto-generate posts from Blueprint pillars + Vyral mix |
| GET | `/api/calendar/posts/{post_id}` | Full post with all variants |
| PATCH | `/api/calendar/posts/{post_id}` | Update Post.scheduled_at (draft or scheduled only) |
| POST | `/api/calendar/posts/{post_id}/variants/generate` | Generate platform-specific variants via Foundation |
| POST | `/api/calendar/posts/{post_id}/publish` | Publish all variants via Arq queue (stagger applied) |
| DELETE | `/api/calendar/posts/{post_id}` | Delete a draft post (cascades variants + attempts) |

### GET /api/calendar
```json
Query:    ?from_date=2026-05-27&to_date=2026-06-26 (both optional)
Response: {
  "posts": [
    {
      "id": "uuid", "bucket": "viral", "scheduled_at": "2026-05-28T15:00:00+00:00",
      "status": "draft", "source": "auto_plan",
      "caption_preview": "First 80 chars...",
      "platforms_with_variants": ["base", "facebook"],
      "created_at": "..."
    }
  ],
  "from": "2026-05-27", "to": "2026-06-26"
}
```

### POST /api/calendar/auto-plan
```json
Request:  { "slot_count": 30, "start_date": "2026-05-27" } (both optional)
Response: {
  "ok": true,
  "posts_created": 30,
  "mix_actual": { "viral": 12, "brand": 9, "personal": 6, "conversion": 3, "podcast": 0 },
  "posts": [ { "id", "bucket", "pillar", "scheduled_at", "caption_preview" } ]
}
Notes:
  Loads Blueprint pillars + vyral_mix (or defaults if missing).
  Anti-clumping bucket sequence — no 3 consecutive same bucket.
  Generates base captions concurrently via Foundation (semaphore=8, gpt-4o, temp=0.8).
  Creates Post.status='draft', source='auto_plan', and PostVariant(platform='base').
  Logs each generation as [auto_plan.generated].
```

### GET /api/calendar/posts/{post_id}
```json
Response: {
  "id": "...", "bucket": "viral", "scheduled_at": "...",
  "status": "draft", "source": "auto_plan",
  "variants": [
    { "id": "...", "platform": "base", "caption": "...", "first_comment": null,
      "media_urls": [], "platform_specific": {"pillar": "Market intelligence"} },
    { "id": "...", "platform": "facebook", "caption": "...", "first_comment": null,
      "media_urls": [], "platform_specific": {} }
  ]
}
```

### PATCH /api/calendar/posts/{post_id}
```json
Request:  { "scheduled_at": "2026-06-01T15:00:00Z" }
Response: { "id": "...", "bucket": "...", "scheduled_at": "...", "status": "..." }
Errors:   400 if status not in ('draft', 'scheduled') | 404 if post not found
```

### POST /api/calendar/posts/{post_id}/variants/generate
```json
Request:  { "platforms": ["linkedin", "facebook", "instagram"] } (optional, default same)
Response: {
  "ok": true,
  "generated": [ { "id", "platform", "caption", "first_comment" } ],
  "skipped":   ["base"]  // platforms already present
}
Notes:
  Loads base PostVariant caption as source content.
  Per-platform style:
    linkedin   = professional, 3-4 sentences, no hashtags
    instagram  = conversational, line breaks, 5-8 sentences + 10-hashtag first_comment
    facebook   = friendly community, 2-3 sentences, no hashtags
    x          = under 280 chars, no hashtags
  Concurrent generation via asyncio (semaphore=3). All calls route through get_brand_context().
  Logs each as [variant.generated].
```

### POST /api/calendar/posts/{post_id}/publish
```json
Request:  (no body)
Response: {
  "ok": true,
  "enqueued": [ { "platform": "linkedin", "attempt_id": "uuid", "stagger_s": 0 } ],
  "skipped":  [ { "platform": "tiktok",   "reason": "no_connected_account" } ]
}
Notes:
  Loads all non-base PostVariants for the post.
  Matches each to a non-expired GHL account from ghl_adapter.list_accounts().
  Stagger offsets: linkedin=0, x=60, facebook=120, instagram=180, tiktok=240, youtube=300, gmb=360.
  Creates PostAttempt(status='queued') for each, sets Post.status='publishing'.
  Enqueues 'publish_variant' jobs in Arq with _defer_by=stagger_s.
  Worker must be running: venv/bin/python -m arq workers.publish_worker.WorkerSettings
```

### DELETE /api/calendar/posts/{post_id}
```json
Response: { "ok": true, "deleted": "post_id" }
Errors:   400 if status != 'draft' | 404 if not found
Notes:    Cascading delete via FK — removes PostVariants and PostAttempts.
```

---

## Brick the Foreman (Phase 3A)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/walkthrough` | Serve walk-through dashboard (frontend/walkthrough.html) |
| GET | `/permit` | Serve Brick's permit screen (frontend/permit.html) |
| GET | `/api/brick/walkthrough` | Today's walk-through data (greeting, punch list, recent actions, stats) |
| GET | `/api/brick/actions` | List pending punch list actions for location |
| POST | `/api/brick/actions/{id}/approve` | Approve + execute a punch list item (no email — "mark sent manually") |
| POST | `/api/brick/actions/{id}/approve-send` | **Approve & Send** a guest_asset_package — emails the (optionally edited) draft via Gmail send-as, then marks sent |
| POST | `/api/brick/actions/{id}/reject` | Reject punch list item with optional reason |
| GET | `/api/brick/permit` | Current tier + track record stats |
| POST | `/api/brick/permit/promote` | Advance permit tier one step |
| POST | `/api/brick/permit/demote` | Reduce permit tier one step |
| POST | `/api/brick/memory` | Add a standing instruction to brick_memory |
| GET | `/api/brick/memory` | List active brick_memory rows |
| DELETE | `/api/brick/memory/{id}` | Soft-delete a brick_memory row (active=False) |
| POST | `/api/brick/run-planning` | Manually trigger daily planning loop |

### GET /api/brick/walkthrough
```json
Response: {
  "greeting": "Thursday morning. 36 posts closed, nothing queued ahead.",
  "permit_tier": "draftsman",
  "posts_mtd": 36,
  "upcoming_posts": 0,
  "foundation_score": 0.0,
  "foundation_samples": 197,
  "pending_actions": [
    {
      "id": "uuid",
      "action_type": "draft_post",
      "rationale": "36 posts this month means you're closing strong — let's bank one for next week.",
      "payload": { "topic": "...", "bucket": "brand" },
      "requested_at": "ISO timestamp"
    }
  ],
  "recent_actions": [
    { "action_type": "draft_post", "outcome": "success|failure|rejected", "executed_at": "ISO timestamp" }
  ]
}
```

### POST /api/brick/actions/{id}/approve
```json
Response: { "ok": true, "result": { "post_id": "uuid", "topic": "...", "status": "draft" } }
Errors:   403 — tier gate: "Brick's current permit (draftsman) cannot execute send_guest_email (requires gc)"
          400 — action not found or not pending
Notes:    Executes the action after approval. Phase 3A supports draft_post and suggest_post_idea.
          Tier gate checked in execute_action — PermissionError → 403.
```

### POST /api/brick/actions/{id}/reject
```json
Request:  { "reason": "Topic not relevant this week" }   (optional)
Response: { "ok": true, "action_id": "uuid", "status": "rejected" }
Notes:    Sets status=rejected, records reason in review_note.
```

### GET /api/brick/permit
```json
Response: {
  "current_tier": "draftsman",
  "promoted_at": "ISO timestamp",
  "track_record": {
    "total_actions": 2,
    "completed": 1,
    "failed": 0,
    "approvals": 1,
    "rejections": 1
  }
}
```

### POST /api/brick/permit/promote
```json
Request:  {} (no body)
Response: { "ok": true, "previous_tier": "draftsman", "new_tier": "bricklayer" }
Errors:   400 if already at GC tier
```

### POST /api/brick/permit/demote
```json
Request:  {} (no body)
Response: { "ok": true, "previous_tier": "draftsman", "new_tier": "owner_builder" }
Errors:   400 if already at owner_builder tier
```

### POST /api/brick/memory
```json
Request:  { "content": "Never pitch DealCheck on Mondays", "category": "scheduling" }
Response: { "ok": true, "id": "uuid", "content": "...", "category": "..." }
Notes:    Content injected as STANDING INSTRUCTIONS into every planning prompt.
          category is optional free text (defaults to "general").
```

### GET /api/brick/memory
```json
Response: { "memories": [ { "id": "uuid", "content": "...", "category": "...", "active": true, "created_at": "...", "last_referenced_at": "..." } ] }
Notes:    Returns only active (soft-not-deleted) rows.
```

### DELETE /api/brick/memory/{id}
```json
Response: { "ok": true }
Notes:    Soft delete — sets active=False. Row preserved for audit trail.
```

### POST /api/brick/run-planning
```json
Response: {
  "ok": true,
  "greeting": "Thursday morning. 36 posts closed, nothing queued ahead.",
  "actions_created": ["draft_post", "draft_post", "suggest_post_idea"],
  "walk_through_items": [
    { "action_type": "draft_post", "rationale": "...", "payload": {"topic":"...","bucket":"..."} }
  ]
}
Notes:    Triggers the same logic as the 4am cron. Useful for manual testing.
          Sends Telegram notification on completion (if configured).
          Active brick_memory rows are injected as STANDING INSTRUCTIONS into the planning prompt.
          last_referenced_at updated for each memory row read.
```

---

## Phase 5 — Projects (Job Site + Ship It)

### Pages

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/projects` | Serve projects.html — Job Site (project list) |
| GET | `/project/{project_id}` | Serve project.html — Ship It wizard (4-step review) |

### Project API

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/projects` | List projects (optional `?status=review&limit=50`) |
| GET | `/api/projects/{id}` | Single project detail |
| PATCH | `/api/projects/{id}` | Update editable fields |
| POST | `/api/projects/{id}/transition` | State-machine transition |
| GET | `/api/projects/{id}/clips` | List clips for project (rendered_url returns /video endpoint, not filesystem path) |
| GET | `/api/projects/{id}/clips/{clipId}/video` | Stream rendered MP4 for in-browser preview |
| PATCH | `/api/projects/{id}/clips/{clipId}` | Update clip caption/status/hook_text |
| POST | `/api/projects/{id}/ship-it` | Hero button — trigger full pipeline |
| POST | `/api/projects/from-upload` | Phase C — upload pre-recorded file → project + transcription |
| POST | `/api/projects/{id}/schedule-closing` | Step 4 — schedule publish + create posts |
| POST | `/api/projects/{id}/generate-title` | Generate a clean episode title from the transcript (GPT-4o); saves `project.title` |
| POST | `/api/projects/{id}/build-asset-package` | Build guest asset package(s) → Drive folder + uploads + drafted email → Punch List |
| POST | `/api/projects/{id}/guest-assets/build` | Step 4 inline — capture recipient {name,email}, link guest, build Drive package + drafted email |
| GET | `/api/projects/{id}/guest-assets` | Latest pending guest_asset_package for this project (email + Drive link for inline review/send) |
| GET | `/api/projects/{id}/source-video` | Stream the current take (edited cut if any, else raw). `?download=1` → attachment, clean title filename (raw full file, no clips) |
| GET | `/api/projects/{id}/download-final` | Download ONE full video = current-take video + polished loudnorm audio muxed in (no clips/Shorts/distribution). Caches `{stem}.final.mp4` by mtime |
| GET | `/api/projects/{id}/clips/{clipId}/video.mp4` | Alias of `/video` with a real extension so external fetchers (GHL) classify it as video |
| POST | `/api/projects/{id}/distribute-shorts` | Post the episode's rendered Shorts to Instagram + TikTok via GHL as **drafts**. Body `{platforms:["instagram","tiktok"], max_clips:3}`. Uploads each clip to the GHL media library (GHL-hosted CDN — no public URL/tunnel needed) then drafts one post per platform. Review + publish in the GHL planner. **Idempotent** — clip/platform pairs already drafted are recorded at `project.legacy_metadata.shorts_distributed` ({clip_id: [platform]}) and returned in `skipped` with reason `already_drafted`; pass `force:true` to re-draft. A clip drafted to one platform only is still eligible for the other. In-app trigger: project Step 3 "📲 Send to Instagram + TikTok" |

### GET /api/projects
```json
Query:    ?status=review&limit=20 (both optional)
Response: [ { "id", "title", "status", "wizard_step", "episode_number", "mp3_url",
              "transcript", "show_notes", "sponsor_placement", "guest_ids",
              "closing_scheduled_at", "closed_at", "created_at", "updated_at" } ]
```

### POST /api/projects/from-upload
```
Request:  multipart/form-data — file (UploadFile, required), title (str, optional)
Response: { "project_id": "uuid", "project": {...} }
Accepted: .mp4, .mov, .webm, .mkv, .mp3, .m4a, .wav, .flac, .aac
Errors:   400 — unsupported extension | 500 — location not configured or DB error
Notes:    Saves file to data/recordings/{project_id}.{ext}. Creates Project with
          status='recording_done', transcription_status='pending'.
          Kicks off Whisper transcription in background immediately.
          Caller redirects to /project/{project_id} on 201.
          Uses XMLHttpRequest in the Studio upload panel to show upload progress bar.
```

### POST /api/projects/{id}/ship-it
```json
Request:  (no body)
Response: { "ok": true, "project_id": "uuid", "status": "processing" }
Errors:   400 — Project not in review or recording_done | 404 — Not found
Notes:    Transitions project to 'processing', fires background task:
          a. select_sponsor() round-robin from sponsors.json
          b. detect_clips_for_project() → clip candidates from transcript
          c. render_all_clips() → 9:16 MP4s + SRTs in data/project_clips/{id}/
          d. Foundation show_notes + clip_captions via get_brand_context()
          e. Persists all to DB, transitions to 'review'
```

### POST /api/projects/{id}/schedule-closing
```json
Request:  { "closing_at": "2026-06-01T08:00:00Z", "platforms": ["linkedin","facebook"] }
Response: { ...project dict..., "message": "Closing lined up for June 1 at 8:00 AM. ..." }
Errors:   400 — Project must be in 'review' | 404 — Not found
Notes:    Transitions project to 'scheduled'.
          Auto-assigns episode_number = MAX(episode_number)+1 if not already set (starts at 101).
          Fires four background tasks:
            1. _update_guest_statuses — advances linked guests → 'recorded'
            2. _create_closing_posts  — creates Post+PostVariant rows per platform with stagger
            3. _distribute_project   — uploads to Buzzsprout (private draft) + YouTube (private),
               persists buzzsprout_url/buzzsprout_episode_id/youtube_url/youtube_video_id,
               adds entry to pipeline/scheduler queue so flip_to_public() fires at closing_at.
            4. _build_guest_asset_package — per linked guest: creates a Drive folder + uploads
               (assembled MP3, source video, transcript.txt, show notes, top-2 Shorts by virality),
               writes assets_drive_url back to the guest, drafts the asset email in JP's voice
               (Foundation), and drops a 'guest_asset_package' item on the Punch List for one-tap
               approve. Degrades gracefully when Drive isn't configured (email still drafts with
               episode links; uploads skipped). Approving stamps guest.assets_sent_at; Gmail
               send-as (Phase 6) plugs into the same dispatch branch later.
          Show notes converted from Markdown → HTML before Buzzsprout upload.
          YouTube uploads PUBLIC by default (env override PODCLICK_YOUTUBE_PRIVACY=private|unlisted|public).
Response fields added (Phase B): buzzsprout_url, buzzsprout_episode_id, youtube_url,
          youtube_video_id, legacy_metadata (all nullable until distribution completes).
```

### POST /api/projects/{id}/transition
```json
Request:  { "new_status": "review" }
Response: { ...updated project dict... }
State machine: draft→recording_done | recording_done→processing|review |
               processing→review|failed | review→scheduled|closing |
               scheduled→closing | closing→closed|failed | failed→review
```

### POST /api/brick/actions/{action_id}/approve-send
```json
Request:  { "email_body": "<edited full email incl. 'Subject:' line>", "send": true }   (both optional)
Response: { "ok": true, "sent": true, "to": "guest@x.com", "gmail_email": "jp@titanreteam.com", "result": {...} }
Errors:
  409 { "ok": false, "needs_gmail": true, "auth_url": "/api/gmail/auth" } — Gmail not connected (nothing sent/marked)
  400 — wrong action_type / already actioned / no recipient
  502 — Gmail send failed
Notes:
  The ONLY path that emails a guest. send=false → marks sent WITHOUT emailing (user sent it themselves).
  send=true (default) + Gmail not connected → 409 needs_gmail. Splits the "Subject:" line off the
  top of the drafted/edited email; sends the rest as the body via pipeline/gmail_send.send_message
  (run_in_executor). On success calls BrickAgent.approve_action (stamps guest.assets_sent_at, marks executed).
  An edited email_body is persisted back to the action payload before sending so the record matches.
```

### Show schedules — `shows/*.json` lined up on the Content Board (2026-12-08)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/calendar/show-schedule` | Schedule summary; with `?date=YYYY-MM-DD` also the planned episode for that day |
| POST | `/api/calendar/import-show-schedule` | Create one draft podcast post per episode (only the missing ones) |

```json
GET /api/calendar/show-schedule?date=2026-12-14   (optional: &slug=success_agent_daily)
Response: { "ok": true,
            "schedule": { "show", "feed", "cadence", "episodes": 65, "first_date", "last_date",
                          "publish_time": "06:00", "timezone": "America/Denver", "bench": 24 },
            "episode": { "episode": 1, "date", "weekday", "segment", "title", "main_event",
                         "headlines": [], "do_this_today", "anchors": [], "evergreen", "heading" } | null }
Errors:   404 { ok:false, error } — unknown slug / missing or malformed file

POST /api/calendar/import-show-schedule
Request:  { "slug": "success_agent_daily", "dry_run": false, "include_past": false }   (all optional)
Response: { "ok": true, "dry_run": false, "schedule": {...summary},
            "created": [ { "episode", "date", "id" } ]        // "would_create" when dry_run
            "skipped": [ { "episode", "date", "reason": "already on the board" | "in the past" } ] }
Notes:
  Schedules live in shows/<slug>.json (exported from episode-builder/calendar.ts by
  `cd episode-builder && bun run export-schedule.ts`). Logic in services/show_schedule.py.
  Post: bucket='podcast', source='manual', status='draft', scheduled_at = publish_time in the
  schedule's timezone (06:00 America/Denver = 13:00 UTC in winter), base_caption = the plan
  (🎙️ <show> · Ep N — <title>, segment, Main Event, headlines, Do This Today, dates to verify).
  Idempotent: an episode is skipped when a podcast post on the same local date mentions the
  show name (survives hand edits to the rest of the caption). Past dates skipped unless include_past.
  Drafts only — nothing is published.
```

### Daily-show pickup — finished episode → Buzzsprout (2026-12-08)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/daily-show/pickup` | Where a day's Success Agent Daily episode stands (`?date=YYYY-MM-DD`, default today in show time) |
| POST | `/api/daily-show/pickup` | Pull that day's episode from the bucket, upload it to Buzzsprout privately, line up the release |

```json
GET /api/daily-show/pickup?date=2026-12-14
Response: { "ok": true, "date", "enabled": bool, "bucket": "https://storage.googleapis.com/<bucket>" | null,
            "record": { "status": "uploading|uploaded|queued|failed", "title", "attempts",
                        "buzzsprout_episode_id", "queue_entry_id", "release_at", "error" } | null }

POST /api/daily-show/pickup
Request:  { "date": "2026-12-14", "force": false }
Response: { "ok": true|false, "status": "queued|already|not_ready|no_episode|no_bucket|busy|stuck|failed",
            "date", "message"?, ...record }
Errors:   400 bad date · 502 when the Buzzsprout upload failed
Notes:
  Reads <bucket>/drafts/<date>/buzzsprout.json + episode.mp3 (written by episode-builder/).
  Uploads with private=true and a blank episode number, then add_to_queue(job_id=
  "success_agent_daily:<date>", source="automation") at the schedule's publish time (06:00
  America/Denver) or now+2 min if that passed; the release worker flips it public.
  Automatic: the release worker calls services/daily_show_pickup.tick() each pass when
  DAILY_SHOW_PICKUP=true — weekdays with a planned episode, 04:00–11:00 show time, every 5 min
  until the draft lands, 3 tries on failure. Automatic pickup skips a build whose built_at is
  more than 8 h before the release (an old test run); the button with force takes it anyway. "uploading" (interrupted) is never retried
  automatically: force only after checking Buzzsprout. State: data/daily_show_pickups.json.
  Env: DAILY_SHOW_PICKUP, PODCLICK_GCS_BUCKET or PODCLICK_PUBLIC_BASE_URL.
  Private storage: PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT selects a bucket-only reader.
  Local gcloud must be signed in and allowed to impersonate it; tokens cache for <=45 minutes.
  PODCLICK_GCLOUD_PATH optionally overrides the executable. Renew expired sessions with gcloud
  auth login. Optional legacy PODCLICK_GCS_CREDENTIALS_FILE selects an ignored service-account
  JSON file instead (relative to repo root); impersonation takes precedence. Google auth is sent only to the configured
  storage.googleapis.com bucket; redirects are not followed with credentials. A private 403
  is a failure, while 404 means not ready. Custom public-base hosts receive no Google token.
```

### POST /api/studio/re-daily-brief
```json
Request:  { "topic": "", "length_min": 20, "add_to_board": true, "date": "YYYY-MM-DD" }  (all optional)
Response: { "ok": true, "title", "hook", "script", "word_count", "est_minutes",
            "used_foundation", "sample_count", "post_id", "planned_episode" }
Show plan (2026-12-08): when `date` has a lined-up show episode (shows/success_agent_daily.json)
  and `topic` is blank, the episode's plan is the script's focus, length defaults to the
  schedule's length_min (30), the title is "<show> · Ep N — <title>", and add_to_board reuses
  that day's lined-up draft instead of creating a duplicate. 400 on a malformed date.
Notes:
  Generates a teleprompter-ready 15–30 min RE Daily Brief podcast script in the host's
  Foundation voice (get_brand_context, task_type=podcast_script_outline, claude-sonnet-4-5,
  run_in_executor). Cold-open hook → 3-4 industry segments → tactical takeaway → CTA.
  Does NOT invent stats/sources (trends only). add_to_board=true creates a draft Post
  (bucket='podcast', source='manual') dated today 09:00 on the 30-day board.
  Frontend: 🎙️ RE Daily Brief button on /calendar → modal → "🎬 Film This Now" hands the
  (editable) script to the Studio teleprompter via localStorage(podclick_teleprompter_script).
```

---

## AI B-roll auto-edit (2026-07-28)

AI picks cutaway moments from the transcript, pulls matching Pexels stock footage, and composites it
full-frame over the talking head (your audio continues). Engine: `pipeline/broll.py`.

### `POST /api/projects/{id}/auto-broll`
Kicks off a background b-roll edit on the project's current take (edited cut if present, else raw
recording). Returns `{status:"running"}` immediately. No body.

### `GET /api/projects/{id}/auto-broll`
Poll progress. `{status}` ∈ `running` | `done` | `done_none` (AI found no good cutaway moments) |
`failed`; includes `message` and, when done, the b-roll video path. Survives a server restart by
inferring from persisted `legacy_metadata.broll_video_path`.

### `GET /api/projects/{id}/broll-video[?download=1]`
Streams the b-roll'd `.mp4` inline, or `?download=1` for a `{title} (b-roll).mp4` attachment. 404 until
a run has completed.

**Publish wiring (2026-07-28):** when a project has a `broll_video_path`, `_distribute_project`
uploads the **b-roll cut** to YouTube at Closing (preference: b-roll → edited cut → raw). Opt out
per-install with `PODCLICK_PUBLISH_BROLL=0`. Clips/Shorts still build from the edited cut.

**Range support (2026-09-17):** `GET /api/projects/{id}/source-video` now honors HTTP `Range`
requests for inline playback (206 + `Content-Range` + `Accept-Ranges: bytes`). Required for the
editor video to be seekable/scrubbable/fast-forwardable — without it Chrome marks the media
non-seekable. `?download=1` still returns the full file as an attachment.

---

## The Crew — Agents Hub (shipped 2026-10-02)

> Status: **shipped 2026-10-02 (provider live calls unverified; Muse and Higgsfield need keys).** Source: `AGENTS_HUB_SPEC.md` §2.4.  Router: `routers/agents.py`. Declare `/api/agents/jobs...` and `/api/agents/uploads` before `/api/agents/{agent_id}` so "jobs" is never captured as an agent id. All routes sit inside `DeploymentBoundary` like every other studio route. No secret appears in any response; provider state is booleans only.

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/agents` | Serve `frontend/agents.html` (shipped 2026-10-02) |
| GET | `/api/agents` | Roster grouped by category with permit tier, Foundation tier and per-agent state `ready`/`needs_setup`/`not_built` (shipped 2026-10-02) |
| GET | `/api/agents/{agent_id}` | One agent's spec plus its last 5 job summaries; 404 on unknown id (shipped 2026-10-02) |
| POST | `/api/agents/{agent_id}/run` | Validate input and start a job; returns 202 `{job_id, status:"queued"}` (shipped 2026-10-02) |
| GET | `/api/agents/jobs` | List job summaries, newest first (shipped 2026-10-02) |
| GET | `/api/agents/jobs/{job_id}` | Full job record (shipped 2026-10-02) |
| POST | `/api/agents/jobs/{job_id}/approve` | Approve and commit a job in `needs_approval`, with optional edits (shipped 2026-10-02) |
| POST | `/api/agents/jobs/{job_id}/reject` | Reject a job awaiting approval (shipped 2026-10-02) |
| POST | `/api/agents/jobs/{job_id}/cancel` | Cancel a non-terminal job (shipped 2026-10-02) |
| GET | `/api/agents/jobs/{job_id}/files/{name}` | Stream one output file, Range-aware (shipped 2026-10-02) |
| POST | `/api/agents/uploads` | Multipart upload of images/video for agent inputs (shipped 2026-10-02) |

### GET /api/agents (shipped 2026-10-02)
```json
Response: {
  "permit": { "current_tier": "draftsman" },
  "foundation": { "tier": "deep", "sample_count": 198 },
  "categories": [
    { "id": "research", "label": "Research", "agents": [
      { "id": "market_scout", "name": "Market Scout", "category": "research", "job": "...", "icon": "...",
        "state": "ready|needs_setup|not_built", "missing": ["elevenlabs"],
        "foundation": "none|required|optional|inherited",
        "run_tier": "draftsman", "spend_tier": "bricklayer", "commit_tier": null,
        "spends": ["YouTube quota"], "fields": [ ... ] }
    ] }
  ]
}
Notes: `not_built` means the runner module failed to import; the registry tolerates missing runner files
       so lanes can merge in any order. `missing`/`state` are computed from `is_configured()` with no network calls.
```

### POST /api/agents/{agent_id}/run (shipped 2026-10-02)
```json
Request:  { "input": { ... } }
Response: 202 { "job_id": "uuid", "status": "queued" }
Errors:   400 { "error": "...", "fields": { "<name>": "<message>" } } — validation
          404 — unknown agent
          409 { "error": "...", "needs_setup": true, "missing": ["elevenlabs"] } — required provider not configured
          422 { "error": "...", "foundation_not_ready": true } — reuses the existing Foundation error shape
          423 { "error": "not_built" } — runner missing, or PODCLICK_AGENTS_DISABLED=1
```

### GET /api/agents/jobs (shipped 2026-10-02)
```json
Query:    ?agent_id=&status=a,b&limit=25   (limit default 25, max 100)
Response: { "jobs": [ { ...job minus outputs[].value and input..., "output_count": 3 } ] }
Notes:    Newest first by updated_at.
```

### GET /api/agents/jobs/{job_id} (shipped 2026-10-02)
```json
Response: {
  "id": "uuid", "agent_id": "trend_radar",
  "status": "queued|running|needs_approval|committing|done|failed|rejected|cancelled",
  "initiator": "user|brick", "location_id": "...", "input": { ... },
  "steps": [ { "key": "...", "label": "...", "status": "pending|running|completed|failed|skipped",
               "error": null, "started_at": "...", "ended_at": "..." } ],
  "outputs": [ { "id": "o1", "kind": "text|cards|table|json|audio|video|images|file|link", "label": "...",
                 "value": "...", "file": "...", "url": "/api/agents/jobs/{id}/files/{name}", "meta": {} } ],
  "warnings": [ "..." ],
  "foundation": { "used": true, "sample_count": 198, "tier": "deep" },
  "needs_approval": false,
  "approval": { "action_id": "uuid", "summary": "...", "commit_tier": "bricklayer", "current_tier": "draftsman" },
  "commit_result": null, "committed_at": null,
  "usage": [ { "provider": "elevenlabs", "unit": "characters", "amount": 812 } ],
  "error": null, "created_at": "...", "updated_at": "..."
}
Errors:   404
Notes:    Persisted at data/agent_jobs/{job_id}.json (atomic write). Errors are user-facing, Brick voice.
```

### POST /api/agents/jobs/{job_id}/approve (shipped 2026-10-02)
```json
Request:  { "edits": { "<output_id>": "<new value>" } }   (optional; only text/cards outputs are editable)
Response: 200 { "ok": true, "job": { ... } }
Errors:   409 — job is not in needs_approval
Notes:    Idempotent once committed — a second approve returns the stored commit_result.
          Thin wrapper over BrickAction approval (action_type "agent_commit").
```

### POST /api/agents/jobs/{job_id}/reject and /cancel (shipped 2026-10-02)
```json
Reject  Request:  { "reason": "..." }   (optional)       Response: { "ok": true, "job": { ... } }
Cancel  Request:  (no body)                              Response: { "ok": true, "job": { ... } }
Errors: cancel returns 409 if the job is already terminal.
Notes:  Cancel sets a flag checked between steps. A provider job already submitted is not killed; its result is discarded.
```

### GET /api/agents/jobs/{job_id}/files/{name} (shipped 2026-10-02)
```
`name` must match ^[A-Za-z0-9._-]+$ and resolve inside the job's output dir (`..` rejected).
Honors HTTP Range (206 + Content-Range + Accept-Ranges) so <video>/<audio> are seekable — same reason as the 2026-09-17 source-video fix.
```

### POST /api/agents/uploads (shipped 2026-10-02)
```json
Request:  multipart/form-data — files[] (images: jpg/png/webp/heic; video: mp4/mov). Max 25 files, 50 MB each.
Response: { "uploads": [ { "upload_id": "uuid", "filename": "...", "kind": "image|video" } ] }
Notes:    Stored at data/agent_uploads/{upload_id}. A `files` field in an agent's input carries upload ids.
```

### Environment (shipped 2026-10-02)
New settings read via `config.settings` first, `os.getenv` fallback: `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`, `ELEVENLABS_MODEL_ID`, `ELEVENLABS_MAX_CHARS`, `ELEVENLABS_VOICE_SETTINGS`, `HIGGSFIELD_API_KEY`, `HIGGSFIELD_API_SECRET`, `HIGGSFIELD_BASE_URL`, `HIGGSFIELD_MAX_SECONDS`, `PODCLICK_MEDIA_PREFERENCE`, `PODCLICK_AGENTS_DISABLED`. Provider facts: see `MEDIA_PROVIDERS_VERIFIED.md`. Planned contract fix: `/api/yt/content-calendar` and `/api/yt/pillar-plan` gain `get_brand_context` (see BUGS_AND_FIXES 2026-10-01).

### Twin Video agent (`twin_video`) — 2026-11-16

Runs through the same `/api/agents/twin_video/run` and `/api/agents/jobs/...` routes as every other agent; no new route.

```json
Request:  { "input": { "script": "...", "topic": "...", "length": "2", "format": "landscape|vertical", "broll": true, "animate": "3", "captions": true } }
Notes:    One of script or topic is required. `length` (minutes: 1, 2, 3, 5, 8) only applies when the script is drafted from a topic.
          Steps: preflight → script (topic only, Foundation-voiced) → voice (ElevenLabs) → twin (HeyGen) → cutaways (pipeline/broll.py) → captions.
          `animate` (0, 2, 3, 4 or 6; default 3) is how many cutaways become Higgsfield-animated stills, 5 seconds each, spread through the video. The rest use stock footage.
          Outputs: video `twin.mp4` (meta: duration_s, ai_generated, format, cutaways, stock_cutaways, animated_cutaways, captions, caption_timing), the script, usage.
          Never publishes and has no commit step: the job ends with a file to review.
Errors:   409 needs_setup with missing ["elevenlabs"] and/or ["heygen"].
```

New settings (same rules as the other providers): `HEYGEN_API_KEY`, `HEYGEN_AVATAR_ID` (the twin's look id), `HEYGEN_ENGINE` (empty = HeyGen's default), `HEYGEN_RESOLUTION` (default `1080p`), `HEYGEN_MAX_SECONDS` (default 600), `HEYGEN_POLL_TIMEOUT_S` (default 3600), `HEYGEN_BASE_URL`. A script over `ELEVENLABS_MAX_CHARS` (default 5000, about 5 minutes) is refused in preflight, so raise it for longer videos. Cutaways need `PEXELS_API_KEY` and `OPENAI_API_KEY`; without them the job warns and keeps the twin on camera. Animated cutaways also need the Higgsfield key pair; without it the job warns and uses stock footage. The Higgsfield pair is accepted as `HF_API_KEY` / `HF_API_SECRET` or `HIGGSFIELD_API_KEY` / `HIGGSFIELD_API_SECRET`. The animated count is trimmed to fit `HIGGSFIELD_MAX_SECONDS` (default 60) before anything is submitted.

## Page entry points — 2026-10-03

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/` | 302 redirect to `/projects`. The Job Site is the one front door |
| GET | `/legacy/episode-builder` | Serve `frontend/index.html`, the legacy Episode builder (the `/api/process` family and `/ws/*` paths are unchanged) |
| GET | `/editor/{vid_id}` | 302 redirect to `/studio`. The Phase 0 editor stub is retired; use `/project/{id}/edit` |

