from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
import pytest
from services.weekly_download_report import (previous_week, normalize_downloads,
    prepare_episodes, window_count, build_report, markdown)


def test_prior_complete_week_even_on_monday():
    assert previous_week(date(2026, 12, 21)) == (date(2026, 12, 14), date(2026, 12, 21))
    assert previous_week(date(2026, 12, 23)) == (date(2026, 12, 14), date(2026, 12, 21))


@pytest.mark.parametrize('data', [{}, [{'episode_id': 1, 'total': -1}],
    [{'episode_id': 1, 'total': True}], [{'episode_id': 1, 'total': '2'}],
    [{'episode_id': 1, 'total': 2}, {'episode_id': 1, 'total': 2}]])
def test_missing_or_malformed_stats_not_zero(data):
    with pytest.raises(ValueError): normalize_downloads(data)


def test_empty_success_is_zero_and_windows_require_completeness():
    assert normalize_downloads([]) == {}
    counts = {'2026-12-%02d' % d: {'1': 2} for d in range(14, 21)}
    assert window_count('1', date(2026, 12, 14), 7, date(2026, 12, 21), counts) == 14
    assert window_count('2', date(2026, 12, 14), 7, date(2026, 12, 21), counts) == 0
    assert window_count('1', date(2026, 12, 14), 7, date(2026, 12, 20), counts) is None
    del counts['2026-12-15']
    assert window_count('1', date(2026, 12, 14), 7, date(2026, 12, 21), counts) is None


def test_public_only_timezone_and_daily_identity():
    def ep(n, title, **kwargs):
        return dict(id=n, title=title, private=False, published_at='2026-12-15T01:00:00Z', **kwargs)
    raw=[ep(1,'Success Agent Daily | Rentals'), ep(2,'Interview'), ep(3,'Custom title'),ep(4,'Draft'),ep(5,'Future')]
    raw[3]['private']=True; raw[4]['published_at']='2026-12-22T01:00:00Z'
    rows=prepare_episodes(raw,{'2026-12-14':{'buzzsprout_episode_id':'3'}}, {'episodes':[]},ZoneInfo('America/New_York'),date(2026,12,21))
    assert len(rows)==3
    assert rows[0]['published']=='2026-12-14'
    assert rows[0]['topic']=='Investing'
    assert rows[1]['format']=='Other feed episodes / interviews'
    assert rows[2]['format']=='Daily'


def test_unknown_downloads_and_no_false_winner_or_growth():
    days={'2026-12-%02d'%d:{} for d in range(7,21)}
    days['2026-12-14']={'1':4,'99':2}
    eps=[dict(id='1',title='Test',published='2026-12-14',format='Daily',topic='Investing')]
    r=build_report(eps,days,date(2026,12,14),date(2026,12,21),'America/New_York')
    assert r['total_downloads']==6 and r['unclassified_downloads']==2
    assert r['week_over_week_percent'] is None
    assert r['episodes'][0]['first_7_days']==4
    assert r['episodes'][0]['first_30_days'] is None
    assert 'Too early' in markdown(r)
    del days['2026-12-07']
    with pytest.raises(ValueError): build_report(eps,days,date(2026,12,14),date(2026,12,21),'America/New_York')


def test_medians_separate_interviews_and_partial_episodes():
    days={'2026-12-%02d'%d:{} for d in range(7,21)}
    eps=[]
    for i,(topic,n) in enumerate([('Investing',10)]*3+[('AI workflows',5)]*3):
        eid=str(i);eps.append(dict(id=eid,title='Episode',published='2026-12-14',format='Daily',topic=topic));days['2026-12-14'][eid]=n
    eps.append(dict(id='int',title='Guest',published='2026-12-14',format='Other feed episodes / interviews',topic=None));days['2026-12-14']['int']=1000
    eps.append(dict(id='new',title='New',published='2026-12-20',format='Daily',topic='AI workflows'));days['2026-12-20']['new']=999
    r=build_report(eps,days,date(2026,12,14),date(2026,12,21),'America/New_York')
    topics={t['topic']:t for t in r['topics']}
    assert topics['Investing']['median_7_days']==10
    assert topics['AI workflows']['median_7_days']==5
    assert topics['AI workflows']['mature_7_day_episodes']==3
    assert 'leader(s): **Investing**' in markdown(r)
