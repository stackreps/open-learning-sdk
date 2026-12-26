"""A deliberately simple spaced repetition rule.

The first successful review uses a fixed interval per rating. Every further
successful review multiplies the previous interval by a fixed factor. A failed
review resets the item to a short interval.

All default values are experimental. They are round numbers chosen for
readability and have not been scientifically validated.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from .models import Rating, ReviewState, ValidationError, to_utc


@dataclass(frozen=True)
class RepetitionParameters:
    """Experimental defaults that can be replaced by the developer."""

    again_interval: timedelta = timedelta(minutes=10)
    hard_interval: timedelta = timedelta(days=1)
    good_interval: timedelta = timedelta(days=3)
    easy_interval: timedelta = timedelta(days=5)
    hard_factor: float = 1.2
    good_factor: float = 2.0
    easy_factor: float = 3.0
    minimum_interval: timedelta = timedelta(minutes=10)
    maximum_interval: timedelta = timedelta(days=365)

    def __post_init__(self) -> None:
        intervals = (
            self.again_interval,
            self.hard_interval,
            self.good_interval,
            self.easy_interval,
        )
        for interval in (*intervals, self.minimum_interval, self.maximum_interval):
            if not isinstance(interval, timedelta) or interval.microseconds:
                raise ValidationError("intervals must be timedeltas of whole seconds")
        if self.minimum_interval <= timedelta(0):
            raise ValidationError("minimum_interval must be positive")
        if self.minimum_interval > self.maximum_interval:
            raise ValidationError("minimum_interval must not exceed maximum_interval")
        if list(intervals) != sorted(intervals):
            raise ValidationError(
                "initial intervals must not decrease from again to easy"
            )

        factors = (self.hard_factor, self.good_factor, self.easy_factor)
        for factor in factors:
            if (
                isinstance(factor, bool)
                or not isinstance(factor, (int, float))
                or not math.isfinite(factor)
                or factor <= 1
            ):
                raise ValidationError("factors must be finite numbers greater than 1")
        if list(factors) != sorted(factors):
            raise ValidationError("factors must not decrease from hard to easy")


DEFAULT_PARAMETERS = RepetitionParameters()


def next_state(
    state: ReviewState,
    rating: Rating,
    now: datetime,
    parameters: RepetitionParameters = DEFAULT_PARAMETERS,
) -> ReviewState:
    """Return the state that follows a review at ``now``."""
    if not isinstance(rating, Rating):
        raise ValidationError("rating must be a Rating")
    now = to_utc(now, "now")
    if state.last_review is not None and now < state.last_review:
        raise ValidationError("a review cannot take place before the previous one")

    if rating is Rating.AGAIN:
        interval = parameters.again_interval
    elif state.repetitions == 0:
        interval = {
            Rating.HARD: parameters.hard_interval,
            Rating.GOOD: parameters.good_interval,
            Rating.EASY: parameters.easy_interval,
        }[rating]
    else:
        factor = {
            Rating.HARD: parameters.hard_factor,
            Rating.GOOD: parameters.good_factor,
            Rating.EASY: parameters.easy_factor,
        }[rating]
        interval = _grow(state.interval, factor, parameters.maximum_interval)

    interval = max(interval, parameters.minimum_interval)
    interval = min(interval, parameters.maximum_interval)
    try:
        next_review = now + interval
    except OverflowError as error:
        raise ValidationError("next review date is out of range") from error

    failed = rating is Rating.AGAIN
    return ReviewState(
        item_id=state.item_id,
        repetitions=0 if failed else state.repetitions + 1,
        interval=interval,
        last_review=now,
        next_review=next_review,
        lapses=state.lapses + 1 if failed else state.lapses,
    )


def _grow(interval: timedelta, factor: float, maximum: timedelta) -> timedelta:
    """Multiply an interval, always growing by at least one second."""
    current = int(interval.total_seconds())
    limit = int(maximum.total_seconds())
    grown = min(current * factor, limit)
    return timedelta(seconds=max(round(grown), current + 1))
