"""Nightly Foundation recompute: the 23-hour freshness check.

computed_at is timestamptz, so Postgres returns an aware datetime. The cron
used to compare it with naive utcnow() and crashed every night with
"can't compare offset-naive and offset-aware datetimes".
"""
from datetime import datetime, timedelta, timezone

from main import foundation_score_is_fresh

UTC = timezone.utc
NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)


def test_aware_last_against_default_now_does_not_raise():
    recent = datetime.now(UTC) - timedelta(hours=1)
    assert foundation_score_is_fresh(recent) is True


def test_aware_last_in_other_zone():
    central = timezone(timedelta(hours=-6))
    two_hours_ago = (NOW - timedelta(hours=2)).astimezone(central)
    assert foundation_score_is_fresh(two_hours_ago, now=NOW) is True


def test_stale_aware_score():
    assert foundation_score_is_fresh(NOW - timedelta(hours=30), now=NOW) is False


def test_naive_last_treated_as_utc():
    naive = (NOW - timedelta(hours=1)).replace(tzinfo=None)
    assert foundation_score_is_fresh(naive, now=NOW) is True
    assert foundation_score_is_fresh(naive - timedelta(hours=30), now=NOW) is False


def test_naive_now_with_aware_last():
    naive_now = NOW.replace(tzinfo=None)
    assert foundation_score_is_fresh(NOW - timedelta(hours=1), now=naive_now) is True


def test_no_previous_score():
    assert foundation_score_is_fresh(None, now=NOW) is False
