from datetime import datetime, timedelta, timezone

import pytest

from stackreps_learning import (
    Rating,
    RepetitionParameters,
    ReviewState,
    ValidationError,
    next_state,
)

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def review(state, *ratings, parameters=RepetitionParameters()):
    """Apply ratings one after another, each exactly when it is due."""
    for rating in ratings:
        state = next_state(state, rating, state.next_review or NOW, parameters)
    return state


@pytest.mark.parametrize(
    ("rating", "interval", "repetitions", "lapses"),
    [
        (Rating.AGAIN, timedelta(minutes=10), 0, 1),
        (Rating.HARD, timedelta(days=1), 1, 0),
        (Rating.GOOD, timedelta(days=3), 1, 0),
        (Rating.EASY, timedelta(days=5), 1, 0),
    ],
)
def test_first_review(rating, interval, repetitions, lapses):
    assert next_state(ReviewState("a"), rating, NOW) == ReviewState(
        item_id="a",
        repetitions=repetitions,
        interval=interval,
        last_review=NOW,
        next_review=NOW + interval,
        lapses=lapses,
    )


@pytest.mark.parametrize(
    ("rating", "days"), [(Rating.HARD, 3.6), (Rating.GOOD, 6), (Rating.EASY, 9)]
)
def test_second_review_multiplies_interval(rating, days):
    state = review(ReviewState("a"), Rating.GOOD, rating)
    assert state.interval == timedelta(days=days)
    assert state.repetitions == 2


@pytest.mark.parametrize("rating", [Rating.HARD, Rating.GOOD, Rating.EASY])
def test_repeated_success_increases_interval_up_to_maximum(rating):
    maximum = RepetitionParameters().maximum_interval
    state = review(ReviewState("a"), rating)
    for _ in range(60):
        previous, state = state, review(state, rating)
        assert state.interval > previous.interval or state.interval == maximum
    assert state.interval == maximum


def test_failure_after_success_resets_progress():
    learned = review(ReviewState("a"), Rating.GOOD, Rating.GOOD, Rating.GOOD)
    failed = review(learned, Rating.AGAIN)
    assert failed.interval == timedelta(minutes=10) < learned.interval
    assert (failed.repetitions, failed.lapses) == (0, 1)

    recovered = review(failed, Rating.GOOD)
    assert recovered.interval == timedelta(days=3)
    assert (recovered.repetitions, recovered.lapses) == (1, 1)


def test_minimum_and_maximum_interval_are_enforced():
    parameters = RepetitionParameters(
        minimum_interval=timedelta(hours=1), maximum_interval=timedelta(days=4)
    )
    new = ReviewState("a")
    assert review(new, Rating.AGAIN, parameters=parameters).interval == timedelta(
        hours=1
    )
    assert review(new, Rating.EASY, parameters=parameters).interval == timedelta(days=4)


def test_success_grows_even_the_shortest_interval():
    second = timedelta(seconds=1)
    parameters = RepetitionParameters(
        again_interval=second,
        hard_interval=second,
        minimum_interval=second,
        hard_factor=1.001,
    )
    state = review(ReviewState("a"), Rating.HARD, Rating.HARD, parameters=parameters)
    assert state.interval == timedelta(seconds=2)


def test_other_timezones_are_converted_to_utc():
    local = NOW.astimezone(timezone(timedelta(hours=5, minutes=30)))
    state = next_state(ReviewState("a"), Rating.GOOD, local)
    assert state == next_state(ReviewState("a"), Rating.GOOD, NOW)
    assert state.next_review.tzinfo is timezone.utc


def test_calculation_is_deterministic():
    ratings = (Rating.GOOD, Rating.HARD, Rating.AGAIN, Rating.EASY, Rating.GOOD)
    assert review(ReviewState("a"), *ratings) == review(ReviewState("a"), *ratings)


def test_invalid_review_input():
    with pytest.raises(ValidationError, match="timezone-aware"):
        next_state(ReviewState("a"), Rating.GOOD, datetime(2030, 1, 1))
    with pytest.raises(ValidationError, match="rating"):
        next_state(ReviewState("a"), "good", NOW)
    with pytest.raises(ValidationError, match="before the previous"):
        next_state(
            review(ReviewState("a"), Rating.GOOD), Rating.GOOD, NOW - timedelta(days=1)
        )
    with pytest.raises(ValidationError, match="out of range"):
        next_state(
            ReviewState("a"), Rating.GOOD, datetime.max.replace(tzinfo=timezone.utc)
        )


@pytest.mark.parametrize(
    "values",
    [
        {"good_factor": 1.0},
        {"good_factor": float("nan")},
        {"good_factor": 5.0},
        {"good_factor": "2"},
        {"good_interval": timedelta(days=9)},
        {"good_interval": 3},
        {"minimum_interval": timedelta(0)},
        {"minimum_interval": timedelta(days=400)},
    ],
)
def test_invalid_parameters(values):
    with pytest.raises(ValidationError):
        RepetitionParameters(**values)
