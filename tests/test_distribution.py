from datetime import date, datetime, timedelta, timezone

import pytest

from stackreps_learning import (
    LearningItem,
    Rating,
    ReviewState,
    ValidationError,
    create_study_plan,
    next_state,
)

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)


def make_items(count):
    return [LearningItem(str(n), f"Question {n}", f"Answer {n}") for n in range(count)]


def new_counts(plan):
    return [len(day.new_item_ids) for day in plan.days]


def new_ids(plan):
    return [item_id for day in plan.days for item_id in day.new_item_ids]


def test_equal_distribution():
    items = make_items(100)
    plan = create_study_plan(items, start=NOW, days=10, max_new_per_day=10)
    assert new_counts(plan) == [10] * 10
    assert new_ids(plan) == [item.id for item in items]
    assert plan.has_sufficient_capacity
    assert plan.days[0].day == date(2030, 1, 1)
    assert plan.days[-1].day == date(2030, 1, 10)


@pytest.mark.parametrize(
    ("count", "days", "expected"),
    [(10, 3, [4, 3, 3]), (2, 4, [1, 1, 0, 0]), (0, 2, [0, 0])],
)
def test_uneven_distribution(count, days, expected):
    plan = create_study_plan(
        make_items(count), start=NOW, days=days, max_new_per_day=10
    )
    assert new_counts(plan) == expected
    assert plan.has_sufficient_capacity


def test_insufficient_capacity_is_reported_without_losing_items():
    items = make_items(10)
    plan = create_study_plan(items, start=NOW, days=2, max_new_per_day=3)
    assert new_counts(plan) == [3, 3]
    assert not plan.has_sufficient_capacity
    assert plan.unassigned_item_ids == ("6", "7", "8", "9")
    assert new_ids(plan) + list(plan.unassigned_item_ids) == [i.id for i in items]


def test_reviews_are_independent_and_never_assigned_as_new():
    states = [
        next_state(ReviewState("0"), Rating.GOOD, NOW - timedelta(days=2)),
        next_state(ReviewState("1"), Rating.HARD, NOW - timedelta(days=5)),
        ReviewState("2"),
    ]
    plan = create_study_plan(
        make_items(4), start=NOW, days=2, max_new_per_day=1, states=states
    )
    assert [day.review_item_ids for day in plan.days] == [("1",), ("0",)]
    assert [day.new_item_ids for day in plan.days] == [("2",), ("3",)]


def test_plan_is_deterministic():
    options = {"start": NOW, "days": 3, "max_new_per_day": 4}
    assert create_study_plan(make_items(10), **options) == create_study_plan(
        make_items(10), **options
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"days": 0},
        {"max_new_per_day": 0},
        {"max_new_per_day": 1.5},
        {"start": datetime(2030, 1, 1)},
        {"states": [ReviewState("unknown")]},
        {"states": [ReviewState("0"), ReviewState("0")]},
        {"states": ["0"]},
        {"items": make_items(1) * 2},
    ],
)
def test_invalid_plan_input(changes):
    options = {"items": make_items(2), "start": NOW, "days": 1, "max_new_per_day": 1}
    with pytest.raises(ValidationError):
        create_study_plan(**(options | changes))
