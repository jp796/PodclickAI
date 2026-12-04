# Instagram through your own Meta app

Story Desk can post to Instagram through **your own Meta app** instead of GHL. The
reason: GHL can't set Instagram's **AI label**, and Meta may require that label on
realistic AI video or audio (the HeyGen twin, the cloned voice). Our app sets
`is_ai_generated=true` on every reel, so Instagram shows "AI info" on it.

| | Through GHL (before) | Through your Meta app (now) |
|---|---|---|
| Instagram AI label | not possible | on every reel |
| Facebook Page | GHL | GHL (unchanged) |
| Google Business | GHL | GHL (unchanged) |
| Scheduling | GHL schedules | PodClick queues, publishes 10:01am Central |

Slideshows (photos and text) are not labeled — they aren't AI video, and a wrong
label costs reach.

## How it works

1. You approve a Story Desk draft on /agents (same as today).
2. Facebook and Google Business are scheduled in GHL as before. Instagram goes into
   `data/ig_queue.json` for the next open day at 10:00am Central.
3. Every day at 10:01am Central (and once whenever PodClick starts) the publisher
   posts what's due: it creates the reel on Instagram with the AI flag, waits for
   Instagram to process the video, then publishes it.
4. Anything that goes wrong is sent to Telegram:
   - **failed** — Instagram rejected it; nothing went out.
   - **needs_review** — the publish step errored, so it may or may not be live. Check
     the account before re-posting. Never retried automatically.
   - **stale** — more than a day late (Mac off for a day). Skipped, not posted late.

The video is still uploaded to the GHL media library — that's the public URL
Instagram downloads it from.

## One-time setup (about 15 minutes)

The app stays in **Development mode**. Your own account, with you as the app's
admin, only needs Standard Access, so there is **no App Review**. Don't switch the
app to Live.

1. **Make @theaiagentjp a professional account** (Business or Creator) in the
   Instagram app: Settings → Account type and tools → Switch to professional account.
2. **Create the app** in the Facebook **Developer** dashboard:
   https://developers.facebook.com/apps/ → Create app → pick the **Instagram** use
   case (manage messaging and content on Instagram). Business type if asked.
3. **Generate a token**: in the app, Instagram → **API setup with Instagram login** →
   **Generate access tokens** → **Add account** → sign in as @theaiagentjp and allow
   it. If Instagram asks you to accept a tester invite, do it there
   (Settings → Apps and websites → Tester invites). Then click **Generate token**
   and copy it. Permissions needed: `instagram_business_basic`,
   `instagram_business_content_publish`.
4. **Give it to PodClick** (paste when asked — it isn't shown on screen):
   ```bash
   cd ~/podcast-studio && venv/bin/python meta_ig_connect.py
   ```
5. **Prove the AI flag and video URL work, without posting anything:**
   ```bash
   cd ~/podcast-studio && venv/bin/python meta_ig_connect.py --check-video <a GHL video URL>
   ```
   "FINISHED" means Instagram accepted `is_ai_generated` and fetched the video.
6. **Restart PodClick.** The log shows
   `[ig.cron] Instagram publisher registered — fires 10:01 America/Chicago (Meta connector on)`.

Check on it any time:
```bash
cd ~/podcast-studio && venv/bin/python meta_ig_connect.py --status
```

## Token

The token is good for 60 days. PodClick keeps it in `data/meta_instagram.json`
(readable only by you) and refreshes it automatically once a week. If a refresh
fails close to expiry, Telegram tells you; run step 3–4 again. You can also seed it
with `META_IG_ACCESS_TOKEN` in `.env` instead of step 4.

## Turning it off

Delete `data/meta_instagram.json` (and `META_IG_ACCESS_TOKEN` if you set it) and
restart. Story Desk goes back to scheduling Instagram in GHL. Posts already in the
queue stay there unpublished; `--status` lists them.

## Code

- `services/meta_instagram.py` — Instagram API client + token store
- `services/ig_queue.py` — queue and daily publisher
- `services/meta_adapter.py` — `MetaInstagramAdapter`, the `SocialService` for it
- `services/agents/runners/local_story.py` — routes Instagram here when connected
- `meta_ig_connect.py` — connect / status / check-video
- `main.py` — `ig_publisher` cron (10:01 Central) + startup catch-up
