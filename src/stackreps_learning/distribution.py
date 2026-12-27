"""Distribution of new learning items over several study days."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from .models import (
    LearningItem,
    Rating,
    ReviewState,
    ValidationError,
    require_int,
    to_utc,
    validate_items,
)
from .repetition import DEFAULT_PARAMETERS, RepetitionParameters, next_state
from .scheduler import forecast_reviews, scheduled_reviews


@dataclass(frozen=True)
class StudyDay:
    """Work for one UTC calendar day. Reviews come before new items."""

    day: date
    review_item_ids: tuple[str, ...]
    new_item_ids: tuple[str, ...]


@dataclass(frozen=True)
class StudyPlan:
    """A study plan, including any new items that did not fit into it."""

    days: tuple[StudyDay, ...]
    unassigned_item_ids: tuple[str, ...]

    @property
    def has_sufficient_capacity(self) -> bool:
        """Whether every new item was assigned to a day."""
        return not self.unassigned_item_ids


def create_study_plan(
    items: Iterable[LearningItem],
    *,
    start: datetime,
    days: int,
    max_new_per_day: int,
    review_only_days: int = 0,
    states: Iterable[ReviewState] = (),
) -> StudyPlan:
    """Spread new items evenly over the available days.

    Items keep their input order, and daily counts differ by at most one. The
    last ``review_only_days`` of the plan are kept free of new items.
    Reviews that are already scheduled are listed separately and do not use up
    ``max_new_per_day``. New items beyond the total capacity are reported in
    ``StudyPlan.unassigned_item_ids``.
    """
    items = validate_items(items)
    require_int(days, "days", minimum=1)
    require_int(max_new_per_day, "max_new_per_day", minimum=1)
    require_int(review_only_days, "review_only_days")
    if review_only_days >= days:
        raise ValidationError("review_only_days must be less than days")
    states = validate_states(items, states)

    reviewed_ids = {state.item_id for state in states if not state.is_new}
    new_ids = [item.id for item in items if item.id not in reviewed_ids]
    new_item_days = days - review_only_days
    assigned_count = min(len(new_ids), new_item_days * max_new_per_day)
    per_day, remainder = divmod(assigned_count, new_item_days)

    plan_days = []
    position = 0
    for index, forecast in enumerate(forecast_reviews(states, start, days)):
        count = 0
        if index < new_item_days:
            count = per_day + (1 if index < remainder else 0)
        plan_days.append(
            StudyDay(
                day=forecast.day,
                review_item_ids=forecast.item_ids,
                new_item_ids=tuple(new_ids[position : position + count]),
            )
        )
        position += count
    return StudyPlan(tuple(plan_days), tuple(new_ids[position:]))


def preview_study_plan(
    items: Iterable[LearningItem],
    *,
    start: datetime,
    days: int,
    max_new_per_day: int,
    review_only_days: int = 0,
    states: Iterable[ReviewState] = (),
    parameters: RepetitionParameters = DEFAULT_PARAMETERS,
) -> StudyPlan:
    """Extend a study plan with the repetitions that are likely to follow.

    The preview assumes that every item is studied on its planned day and rated
    ``GOOD``. Each item appears at most once per day. Real ratings lead to other
    dates, so the result is an estimate. The given states are not changed.
    """
    items = validate_items(items)
    simulated = {state.item_id: state for state in validate_states(items, states)}
    plan = create_study_plan(
        items,
        start=start,
        days=days,
        max_new_per_day=max_new_per_day,
        review_only_days=review_only_days,
        states=simulated.values(),
    )
    start = to_utc(start, "start")

    preview_days = []
    for index, planned in enumerate(plan.days):
        study_time = start + timedelta(days=index)
        due = [
            (state, max(state.next_review, study_time))
            for state in scheduled_reviews(simulated.values())
            if state.next_review and state.next_review.date() <= planned.day
        ]
        new = [(ReviewState(item_id), study_time) for item_id in planned.new_item_ids]
        for state, review_time in due + new:
            simulated[state.item_id] = next_state(
                state, Rating.GOOD, review_time, parameters
            )
        preview_days.append(
            StudyDay(
                day=planned.day,
                review_item_ids=tuple(state.item_id for state, _ in due),
                new_item_ids=planned.new_item_ids,
            )
        )
    return StudyPlan(tuple(preview_days), plan.unassigned_item_ids)


def validate_states(
    items: Iterable[LearningItem], states: Iterable[ReviewState]
) -> tuple[ReviewState, ...]:
    """Require at most one state per item and no state without an item."""
    known_ids = {item.id for item in items}
    result = tuple(states)
    seen: set[str] = set()
    for state in result:
        if not isinstance(state, ReviewState):
            raise ValidationError("states must contain only ReviewState objects")
        if state.item_id not in known_ids:
            raise ValidationError(f"state for unknown item: {state.item_id!r}")
        if state.item_id in seen:
            raise ValidationError(f"duplicate state for item: {state.item_id!r}")
        seen.add(state.item_id)
    return result
