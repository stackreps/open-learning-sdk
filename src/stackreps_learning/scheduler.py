"""Queries over review states: what is due, overdue and coming up."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .models import ReviewState, require_int, to_utc


@dataclass(frozen=True)
class ForecastDay:
    """Reviews currently scheduled for one UTC calendar day."""

    day: date
    item_ids: tuple[str, ...]


def scheduled_reviews(states: Iterable[ReviewState]) -> tuple[ReviewState, ...]:
    """Return all reviewed states, earliest next review first.

    States with the same review time keep their input order.
    """
    return tuple(state for _, state in _by_review_time(states))


def due_reviews(
    states: Iterable[ReviewState], now: datetime
) -> tuple[ReviewState, ...]:
    """Return states whose next review time is now or in the past."""
    now = to_utc(now, "now")
    return tuple(state for due, state in _by_review_time(states) if due <= now)


def overdue_reviews(
    states: Iterable[ReviewState], now: datetime
) -> tuple[ReviewState, ...]:
    """Return states whose next review time has already passed."""
    now = to_utc(now, "now")
    return tuple(state for due, state in _by_review_time(states) if due < now)


def forecast_reviews(
    states: Iterable[ReviewState], start: datetime, days: int
) -> tuple[ForecastDay, ...]:
    """List the scheduled reviews for each of the next ``days`` UTC days.

    The first day is the day of ``start`` and also contains everything that is
    overdue. Only the next known review of an item is listed, because later
    ones depend on future ratings.
    """
    require_int(days, "days", minimum=1)
    first_day = to_utc(start, "start").date()
    by_day: dict[date, list[str]] = {
        first_day + timedelta(days=offset): [] for offset in range(days)
    }
    for due, state in _by_review_time(states):
        day = max(due.date(), first_day)
        if day in by_day:
            by_day[day].append(state.item_id)
    return tuple(ForecastDay(day, tuple(ids)) for day, ids in by_day.items())


def _by_review_time(
    states: Iterable[ReviewState],
) -> list[tuple[datetime, ReviewState]]:
    """Pair each reviewed state with its next review time, in time order."""
    pairs = [(s.next_review, s) for s in states if s.next_review is not None]
    return sorted(pairs, key=lambda pair: pair[0])
