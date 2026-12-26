"""Distribution of new learning items over several study days."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime

from .models import (
    LearningItem,
    ReviewState,
    ValidationError,
    require_int,
    validate_items,
)
from .scheduler import forecast_reviews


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
    states: Iterable[ReviewState] = (),
) -> StudyPlan:
    """Spread new items evenly over the available days.

    Items keep their input order, and daily counts differ by at most one.
    Reviews that are already scheduled are listed separately and do not use up
    ``max_new_per_day``. New items beyond the total capacity are reported in
    ``StudyPlan.unassigned_item_ids``.
    """
    items = validate_items(items)
    require_int(days, "days", minimum=1)
    require_int(max_new_per_day, "max_new_per_day", minimum=1)
    states = validate_states(items, states)

    reviewed_ids = {state.item_id for state in states if not state.is_new}
    new_ids = [item.id for item in items if item.id not in reviewed_ids]
    assigned_count = min(len(new_ids), days * max_new_per_day)
    per_day, remainder = divmod(assigned_count, days)

    plan_days = []
    position = 0
    for index, forecast in enumerate(forecast_reviews(states, start, days)):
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
