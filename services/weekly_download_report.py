"""Read-only Buzzsprout weekly report. Run: venv/bin/python -m services.weekly_download_report

Reports live under data/download_reports/. No publishing or paid AI calls.
Windows use podcast-local calendar dates, including publication day, not exact
168/720-hour windows. Only complete windows enter topic comparisons.
"""
import argparse
import json
import os
import re
import statistics
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
TIMEZONES = {'Eastern Time (US & Canada)': 'America/New_York',
             'Central Time (US & Canada)': 'America/Chicago',
             'Mountain Time (US & Canada)': 'America/Denver',
             'Pacific Time (US & Canada)': 'America/Los_Angeles'}


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(path)


def dates(start, end):
    while start < end:
        yield start
        start += timedelta(days=1)


def previous_week(today):
    end = today - timedelta(days=today.weekday())
    return end - timedelta(days=7), end


def parse_time(value):
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo is None:
        raise ValueError('Episode publication time must include a timezone')
    return dt


def normalize_downloads(data):
    if not isinstance(data, list):
        raise ValueError('Unexpected Buzzsprout download response')
    result = {}
    for row in data:
        eid, total = row.get('episode_id'), row.get('total')
        if isinstance(eid, bool) or not str(eid).isdigit() or type(total) is not int or total < 0:
            raise ValueError('Invalid episode download count')
        if str(eid) in result:
            raise ValueError('Duplicate episode in daily downloads')
        result[str(eid)] = total
    return result


class Client:
    def __init__(self, token):
        self.token = token
        self.last_request = 0.0

    def get(self, path):
        for attempt in range(3):
            time.sleep(max(0, 1.1 - (time.monotonic() - self.last_request)))
            req = Request('https://www.buzzsprout.com/api' + path, headers={
                'Authorization': 'Token token=' + self.token,
                'Accept': 'application/json', 'User-Agent': 'PodClickWeeklyDownloads/1.0'})
            self.last_request = time.monotonic()
            try:
                with urlopen(req, timeout=30) as response:
                    return json.load(response)
            except HTTPError as exc:
                if attempt < 2 and (exc.code == 429 or exc.code >= 500):
                    time.sleep(2 ** (attempt + 1))
                    continue
                raise RuntimeError('Buzzsprout API returned HTTP %s' % exc.code) from None
        raise RuntimeError('Buzzsprout request failed')


def topic_for(title, segment=''):
    title = title.lower()
    if re.search(r'invest|rental|cash.flow|underwrit|\bflip', title):
        return 'Investing'
    if segment in ('Week Ahead + Rate Desk', 'Data Day', 'Industry Friday'):
        return 'Market and industry'
    if re.search(r'\bai\b|\bgpt\b|agentic|automat', title):
        return 'AI workflows'
    return 'Agent tactics'


def prepare_episodes(raw, pickup, schedule, tz, end):
    planned = {e['date']: e for e in schedule.get('episodes', [])}
    by_id = {str(v['buzzsprout_episode_id']): day for day, v in pickup.items()
             if isinstance(v, dict) and v.get('buzzsprout_episode_id')}
    rows = []
    for ep in raw:
        # Missing privacy metadata is not evidence that an episode is public.
        if ep.get('private') is not False or ep.get('inactive_at') or not ep.get('published_at'):
            continue
        published = parse_time(ep['published_at']).astimezone(tz).date()
        if published >= end:
            continue
        eid, title = str(ep['id']), ep['title']
        daily = eid in by_id or title.lower().startswith('success agent daily')
        plan = planned.get(by_id.get(eid, published.isoformat()), {}) if daily else {}
        rows.append({'id': eid, 'title': title, 'published': published.isoformat(),
                     'format': 'Daily' if daily else 'Other feed episodes / interviews',
                     'topic': topic_for(plan.get('title', title), plan.get('segment', '')) if daily else None})
    return rows


def window_count(eid, start, days, end, daily):
    stop = start + timedelta(days=days)
    if stop > end:
        return None
    keys = [d.isoformat() for d in dates(start, stop)]
    if any(key not in daily for key in keys):
        return None
    return sum(daily[key].get(eid, 0) for key in keys)


def build_report(episodes, daily, start, end, tz_name):
    week_keys = [d.isoformat() for d in dates(start, end)]
    previous_keys = [d.isoformat() for d in dates(start - timedelta(days=7), start)]
    if any(k not in daily for k in week_keys + previous_keys):
        raise ValueError('Missing daily data; cannot report a complete week')
    total = lambda keys: sum(sum(daily[k].values()) for k in keys)
    current, prior = total(week_keys), total(previous_keys)
    rows = []
    for ep in episodes:
        row = dict(ep)
        published = date.fromisoformat(ep['published'])
        row['week_downloads'] = sum(daily[k].get(ep['id'], 0) for k in week_keys)
        row['first_7_days'] = window_count(ep['id'], published, 7, end, daily)
        row['first_30_days'] = window_count(ep['id'], published, 30, end, daily)
        rows.append(row)
    # Topic comparison uses only daily episodes released in the last 90 days.
    cohorts = defaultdict(list)
    for row in rows:
        if row['format'] == 'Daily' and date.fromisoformat(row['published']) >= end - timedelta(days=90):
            cohorts[row['topic']].append(row)
    topics = []
    for topic, members in sorted(cohorts.items()):
        seven = [r['first_7_days'] for r in members if r['first_7_days'] is not None]
        thirty = [r['first_30_days'] for r in members if r['first_30_days'] is not None]
        topics.append({'topic': topic, 'mature_7_day_episodes': len(seven),
                       'median_7_days': statistics.median(seven) if seven else None,
                       'mature_30_day_episodes': len(thirty),
                       'median_30_days': statistics.median(thirty) if thirty else None,
                       'enough_for_directional_comparison': len(seven) >= 3})
    known = {r['id'] for r in rows}
    unclassified = sum(n for k in week_keys for eid, n in daily[k].items() if eid not in known)
    return {'week_start': start.isoformat(), 'week_end': (end - timedelta(days=1)).isoformat(),
            'podcast_timezone': tz_name, 'total_downloads': current, 'previous_week_downloads': prior,
            'week_over_week_percent': round((current - prior) * 100 / prior, 1) if prior else None,
            'unclassified_downloads': unclassified, 'episodes': rows, 'topics': topics,
            'generated_at': datetime.now(timezone.utc).isoformat()}


def markdown(report):
    safe = lambda s: str(s).replace('|', '/').replace('\n', ' ')
    show = lambda v: 'Not available / not mature' if v is None else str(v)
    lines = ['# Weekly podcast downloads', '', '%s through %s (%s)' %
             (report['week_start'], report['week_end'], report['podcast_timezone']), '',
             '**Whole feed:** %s downloads; previous week %s.' % (report['total_downloads'], report['previous_week_downloads']),
             'Week-over-week change: %s.' % (str(report['week_over_week_percent']) + '%' if report['week_over_week_percent'] is not None else 'no nonzero prior-week baseline'), '']
    for group in ('Daily', 'Other feed episodes / interviews'):
        members = [r for r in report['episodes'] if r['format'] == group]
        lines += ['## ' + group, '', 'Downloads this week: **%s**.' % sum(r['week_downloads'] for r in members), '']
        recent = [r for r in members if r['week_downloads'] or r['published'] >= report['week_start']]
        if not recent:
            lines += ['No published episodes with downloads in this reporting week.', '']
            continue
        lines += ['| Episode | Published | This week | First 7 calendar days | First 30 calendar days |', '|---|---|---:|---:|---:|']
        for r in sorted(recent, key=lambda r: (-r['week_downloads'], r['id']))[:20]:
            lines += ['| %s | %s | %s | %s | %s |' % (safe(r['title']), r['published'], r['week_downloads'], show(r['first_7_days']), show(r['first_30_days']))]
        lines += ['', 'Table shows up to 20 episodes by downloads during this week; it is not an age-adjusted ranking.', '']
    lines += ['## Which topics are working?', '', '| Daily topic | Mature 7-day episodes | Median 7-day downloads | Mature 30-day episodes | Median 30-day downloads |', '|---|---:|---:|---:|---:|']
    for t in report['topics']:
        lines += ['| %s | %s | %s | %s | %s |' % (t['topic'], t['mature_7_day_episodes'], show(t['median_7_days']), t['mature_30_day_episodes'], show(t['median_30_days']))]
    eligible = [t for t in report['topics'] if t['enough_for_directional_comparison']]
    if len(eligible) >= 2:
        best = max(t['median_7_days'] for t in eligible)
        leaders = [t['topic'] for t in eligible if t['median_7_days'] == best]
        lines += ['', 'Directional 7-day leader(s): **%s**, median %s. Test another episode in this area before changing the overall mix.' % (', '.join(leaders), best)]
    else:
        lines += ['', '**Too early to name a winning topic.** Wait for at least three mature episodes in each of two topic groups.']
    lines += ['', '## Interpretation', '', '- Windows include publication day and use complete podcast-local calendar dates, not exact 168/720-hour totals. New episodes remain unranked until their window completes.',
              '- Topic groups are inferred from the planned main topic (or title); mixed episodes may need manual relabeling. Topic medians include daily episodes from the last 90 days.',
              '- Compare daily episodes separately from interviews. Check promotion, holidays, guest reach, and sample size before crediting a topic for a difference.',
              '- Downloads measure reach, not listening completion, unique people, or business conversions.',
              '- Historical daily counts are cached; the latest 14 days are refreshed on each run. Older provider revisions may not be reflected.',
              '- Downloads without current public episode metadata: %s (included in whole-feed total only).' % report['unclassified_downloads'],
              '', 'Source: [Buzzsprout download API](https://github.com/buzzsprout/buzzsprout-api/blob/master/sections/stats.md).', '']
    return '\n'.join(lines)


def run(output_dir=None, now=None):
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    token, pid = os.getenv('BUZZSPROUT_API_KEY'), os.getenv('BUZZSPROUT_PODCAST_ID', '')
    if not token or not pid.isdigit():
        raise ValueError('Buzzsprout credentials are not configured')
    client = Client(token)
    podcasts = client.get('/podcasts')
    podcast = next((p for p in podcasts if str(p.get('id')) == pid), None)
    if not podcast or not podcast.get('timezone'):
        raise ValueError('Podcast timezone unavailable; reporting stopped')
    tz_name = TIMEZONES.get(podcast['timezone'], podcast['timezone'])
    tz = ZoneInfo(tz_name)
    now = now or datetime.now(timezone.utc)
    start, end = previous_week(now.astimezone(tz).date())
    raw = client.get('/%s/episodes' % pid)
    if not isinstance(raw, list):
        raise ValueError('Unexpected episode response')
    pickup_path = ROOT / 'data/daily_show_pickups.json'
    pickup = json.loads(pickup_path.read_text()) if pickup_path.exists() else {}
    schedule = json.loads((ROOT / 'shows/success_agent_daily.json').read_text())
    episodes = prepare_episodes(raw, pickup, schedule, tz, end)
    needed = set(dates(start - timedelta(days=7), end))
    for ep in episodes:
        published = date.fromisoformat(ep['published'])
        if ep['format'] == 'Daily' and published >= end - timedelta(days=90):
            for days in (7, 30):
                if published + timedelta(days=days) <= end:
                    needed.update(dates(published, published + timedelta(days=days)))
    if len(needed) > 125:
        raise ValueError('Unexpected report range; stopped before API collection')
    store = ROOT / 'data/download_reports' / pid
    cache_path = store / 'daily-cache.json'
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else {}
    daily = {}
    for day in sorted(needed):
        key = day.isoformat()
        if key not in cache or day >= end - timedelta(days=14):
            counts = normalize_downloads(client.get('/%s/downloads?date=%s' % (pid, key)))
            cache[key] = {'counts': counts, 'fetched_at': datetime.now(timezone.utc).isoformat()}
            atomic_json(cache_path, cache)
        daily[key] = cache[key]['counts']
    report = build_report(episodes, daily, start, end, tz_name)
    stem = 'weekly-' + report['week_end']
    atomic_json(store / (stem + '.json'), report)
    atomic_json(store / 'latest.json', report)
    content = markdown(report)
    (store / (stem + '.md')).write_text(content)
    (store / 'latest.md').write_text(content)
    if output_dir:
        dest = Path(output_dir)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / ('Success-Agent-Downloads-' + report['week_end'] + '.md')).write_text(content)
    print('PASS — report %s; %s feed downloads; %s daily topic groups; %s' % (report['week_end'], report['total_downloads'], len(report['topics']), store / 'latest.md'))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir')
    args = parser.parse_args()
    try:
        run(args.output_dir)
    except Exception as exc:
        # Never print provider response bodies, headers, or credentials.
        raise SystemExit('Report unavailable: ' + (str(exc) if isinstance(exc, (ValueError, RuntimeError)) else type(exc).__name__))
