from datetime import date, datetime, timedelta, timezone

import pytest

from stackreps_learning import (
    ReviewState,
    ValidationError,
    due_reviews,
    forecast_reviews,
    overdue_reviews,
    scheduled_reviews,
)

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def state(item_id, due_in):
    interval = timedelta(days=3)
    next_review = NOW + due_in
    return ReviewState(
        item_id=item_id,
        repetitions=1,
        interval=interval,
        last_review=next_review - interval,
        next_review=next_review,
    )


STATES = [
    ReviewState("new"),
    state("tomorrow", timedelta(days=1)),
    state("exactly-now", timedelta(0)),
    state("very-late", timedelta(days=-2)),
    state("late", timedelta(minutes=-1)),
    state("far-away", timedelta(days=30)),
]


def ids(states):
    return [entry.item_id for entry in states]


def test_due_reviews_start_with_the_most_overdue():
    assert ids(due_reviews(STATES, NOW)) == ["very-late", "late", "exactly-now"]


def test_overdue_reviews_exclude_reviews_due_exactly_now():
    assert ids(overdue_reviews(STATES, NOW)) == ["very-late", "late"]


def test_scheduled_reviews_keep_input_order_for_equal_times():
    states = [state("b", timedelta(0)), state("a", timedelta(0))]
    assert ids(scheduled_reviews(states)) == ["b", "a"]


def test_forecast_puts_overdue_reviews_on_the_first_day():
    forecast = forecast_reviews(STATES, NOW, days=3)
    assert [(entry.day, entry.item_ids) for entry in forecast] == [
        (date(2030, 1, 1), ("very-late", "late", "exactly-now")),
        (date(2030, 1, 2), ("tomorrow",)),
        (date(2030, 1, 3), ()),
    ]


def test_forecast_uses_utc_days():
    local = datetime(2030, 1, 2, 3, 0, tzinfo=timezone(timedelta(hours=9)))
    assert forecast_reviews([], local, days=1)[0].day == date(2030, 1, 1)


def test_invalid_queries():
    with pytest.raises(ValidationError, match="timezone-aware"):
        due_reviews(STATES, datetime(2030, 1, 1))
    for days in (0, -1, 1.5, True):
        with pytest.raises(ValidationError, match="days"):
            forecast_reviews(STATES, NOW, days=days)
