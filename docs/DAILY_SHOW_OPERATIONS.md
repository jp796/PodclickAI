# Success Agent Daily operations

Weekdays, December 14, 2026–March 12, 2027. The existing Buzzsprout feed
releases at 06:00 America/Denver; weekend interviews keep their numbering.

Production is enabled for audio-only episodes (`PODCLICK_VIDEO=false`). Direct
YouTube publishing is off; local Buzzsprout pickup is on. Theme music and brand
images are optional and currently unconfigured.

## Cloud spending controls

The episode builder runs in GitHub Actions. It does not deploy Cloud Run,
Cloud Build or Compute Engine resources. Its dedicated cloud identity has
object access to the episode bucket and signing access on itself, with no
project-wide roles. GitHub federation is restricted to this repository's
numeric owner/repository IDs and its main branch.

- One workflow at a time, with a 150-minute timeout.
- At most two generation attempts per actual Mountain calendar day. Changing
  the requested episode date or forcing a rebuild does not reset that allowance.
- Generation fails closed if bucket size cannot be measured or reaches 20 GiB.
- Maximum 45,000 spoken characters before voice synthesis.
- Maximum 1 GiB of draft files per episode upload.
- Cloud draft objects expire after 14 days; setup and allowance markers after
  two days. Soft-delete retention is disabled for this temporary-output bucket.
- A $10/month project budget sends alerts at 50%, 80% and 100%, alongside the
  existing account-wide $75 budget. These are alerts, **not dollar spending caps**.

Private access limits exposure to unsolicited downloads. Storage volume,
attempt and upload limits bound this workflow; they are not a guarantee that
all Google charges or unrelated resources remain below $10.

## Private storage and local pickup

The bucket stays private. Public bucket access and service-account key creation
are prohibited by the organization and were not enabled. The local app obtains
short-lived credentials by impersonating a bucket-reader identity through the
signed-in gcloud CLI. It cannot write bucket objects. Configure
`PODCLICK_GCS_BUCKET`, `PODCLICK_GCS_IMPERSONATE_SERVICE_ACCOUNT`, and optionally
`PODCLICK_GCLOUD_PATH` in the local environment.

If Google requires user reauthentication, run `gcloud auth login` and retry the
pickup. Authentication failures are reported rather than treated as a missing
episode. HeyGen receives a two-hour signed URL for only its audio clip.

## Release and recovery

`PODCLICK_ENABLED` controls scheduled generation in GitHub. `DAILY_SHOW_PICKUP`
controls the existing local release worker. Keep Podclick and the Mac awake for
pickup and release; do not start a second scheduler process.

The `release` workflow stage restores an existing private draft from the bucket
before uploading it, and rejects missing audio or metadata. Use it to verify or
retry delivery without paying for research, voice, or video generation again.

Automatic pickup rejects test builds made more than eight hours before release.
Do not manually force pickup of an early test: it can enqueue a public release.
An interrupted Buzzsprout upload requires inspection before retry to avoid a
duplicate. See `episode-builder/docs/README.md` for pipeline stages and setup.

## Verification

Focused Python suite: `venv/bin/python -m pytest tests/test_show_schedule.py
tests/test_daily_show_pickup.py tests/test_calendar_page.py tests/test_scheduler.py -q`.
From `episode-builder/`, use Bun 1.4.4: `bun test cost-guard.test.ts publish.test.js`
and `bun run typecheck`.

## Topic performance review

JP approved the revised tactical test on December 9 and asked for occasional
real estate investing angles. Use Buzzsprout's episode statistics to compare
downloads at the same episode age: first 7 days, then first 30 days. Compare
weekday daily episodes separately from weekend interviews. Label the main
angle as agent tactics, market news, AI workflow, or investing; note unusual
promotion or holiday timing before attributing differences to the topic.

Launch is December 14; the first episode reaches seven days on December 21.
Build a baseline from several releases before shifting the topic mix.
Run the read-only collector with `venv/bin/python -m services.weekly_download_report`.
It loads local Buzzsprout credentials, discovers the podcast timezone, and saves
weekly Markdown/JSON plus `latest.md`/`latest.json` beneath
`data/download_reports/<podcast_id>/`. Optional `--output-dir` copies the Markdown
report to a delivery folder. No publishing calls or paid AI generation occur.

The weekly Codex heartbeat delivers the report in JP's setup chat on Mondays
at 09:00 America/Chicago. It requires this Mac and Codex automation execution
to be available; there is no new PodClick background scheduler or dashboard tab.

Reports cover the previous complete Monday–Sunday in the podcast's timezone.
Because Buzzsprout's REST API supplies calendar-date aggregates, the first7/30
metrics include publication day and are calendar-day windows, not exact168/720h
windows. Missing/unmature windows stay unavailable rather than zero. Report
failure does not overwrite a successful latest report. The newest14days are
refreshed each run; older daily counts are cached and can differ from later
provider revisions. Category medians use daily episodes from the last90days;
a directional leader requires3matureepisodes in each of at least2categories.
Other feed episodes/interviews and unmatched downloads are shown separately.
Topic labels are inferred and should be reviewed for mixed subjects.
Reference: https://www.buzzsprout.com/features/podcast-statistics
