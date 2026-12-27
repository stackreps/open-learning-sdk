from datetime import date, datetime, timedelta, timezone

import pytest

from stackreps_learning import (
    LearningItem,
    Rating,
    RepetitionParameters,
    ReviewState,
    ValidationError,
    create_study_plan,
    next_state,
    preview_study_plan,
)

NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)
PLANNERS = pytest.mark.parametrize("planner", [create_study_plan, preview_study_plan])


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


@PLANNERS
def test_review_only_days_have_no_new_items(planner):
    options = {"start": NOW, "days": 6, "max_new_per_day": 2, "review_only_days": 3}
    plan = planner(make_items(5), **options)
    assert new_counts(plan) == [2, 2, 1, 0, 0, 0]
    assert plan.has_sufficient_capacity
    assert planner(make_items(8), **options).unassigned_item_ids == ("6", "7")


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


@PLANNERS
def test_plan_is_deterministic(planner):
    options = {"start": NOW, "days": 20, "max_new_per_day": 4}
    assert planner(make_items(10), **options) == planner(make_items(10), **options)


def review_days(plan):
    """Map each item to the day numbers on which it is reviewed."""
    result = {}
    for number, day in enumerate(plan.days):
        for item_id in day.review_item_ids:
            result.setdefault(item_id, []).append(number)
    return result


def test_preview_adds_future_repetitions_of_new_items():
    items = make_items(3)
    options = {"start": NOW, "days": 25, "max_new_per_day": 1}
    plan = create_study_plan(items[:2], **options)
    preview = preview_study_plan(items[:2], **options)
    # GOOD intervals are 3, 6 and 12 days, counted from the first study day.
    assert review_days(preview) == {"0": [3, 9, 21], "1": [4, 10, 22]}
    assert review_days(plan) == {}
    assert new_counts(preview) == new_counts(plan)


def test_preview_continues_from_existing_states():
    states = [
        next_state(ReviewState("0"), Rating.HARD, NOW - timedelta(days=5)),
        next_state(ReviewState("1"), Rating.GOOD, NOW - timedelta(days=1)),
        next_state(ReviewState("2"), Rating.AGAIN, NOW),
    ]
    original = list(states)
    preview = preview_study_plan(
        make_items(3), start=NOW, days=10, max_new_per_day=1, states=states
    )
    # The overdue item is studied today, then after 2 and 4 more days.
    assert review_days(preview) == {"0": [0, 2, 6], "1": [2, 8], "2": [0, 3, 9]}
    assert preview.days[0].review_item_ids == ("0", "2")
    assert states == original


def test_preview_reports_insufficient_capacity():
    preview = preview_study_plan(make_items(5), start=NOW, days=2, max_new_per_day=2)
    assert preview.unassigned_item_ids == ("4",)
    assert not preview.has_sufficient_capacity


def test_preview_lists_an_item_at_most_once_per_day():
    hour = timedelta(hours=1)
    parameters = RepetitionParameters(
        hard_interval=hour,
        good_interval=hour,
        maximum_interval=5 * hour,
    )
    preview = preview_study_plan(
        make_items(1), start=NOW, days=4, max_new_per_day=1, parameters=parameters
    )
    assert review_days(preview) == {"0": [1, 2, 3]}


def test_preview_uses_utc_days():
    late = datetime(2030, 1, 2, 3, 0, tzinfo=timezone(timedelta(hours=9)))
    preview = preview_study_plan(make_items(1), start=late, days=4, max_new_per_day=1)
    assert preview.days[0].day == date(2030, 1, 1)
    assert review_days(preview) == {"0": [3]}


@PLANNERS
@pytest.mark.parametrize(
    "changes",
    [
        {"days": 0},
        {"max_new_per_day": 0},
        {"max_new_per_day": 1.5},
        {"review_only_days": -1},
        {"review_only_days": 1},
        {"start": datetime(2030, 1, 1)},
        {"states": [ReviewState("unknown")]},
        {"states": [ReviewState("0"), ReviewState("0")]},
        {"states": ["0"]},
        {"items": make_items(1) * 2},
    ],
)
def test_invalid_plan_input(planner, changes):
    options = {"items": make_items(2), "start": NOW, "days": 1, "max_new_per_day": 1}
    with pytest.raises(ValidationError):
        planner(**(options | changes))
