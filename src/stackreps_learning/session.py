"""An Active Recall session with local JSON import and export."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .distribution import (
    StudyPlan,
    create_study_plan,
    preview_study_plan,
    validate_states,
)
from .models import (
    LearningItem,
    Rating,
    ReviewState,
    ValidationError,
    check_fields,
    parse_json,
    parse_timestamp,
    require_int,
    require_text,
    to_utc,
    validate_items,
)
from .repetition import DEFAULT_PARAMETERS, RepetitionParameters, next_state
from .scheduler import (
    ForecastDay,
    due_reviews,
    forecast_reviews,
    overdue_reviews,
    scheduled_reviews,
)

FORMAT_VERSION = 1


class SessionError(RuntimeError):
    """Raised when session steps are called in the wrong order."""


@dataclass(frozen=True)
class Card:
    """The visible side of a learning item. It never contains the answer."""

    id: str
    question: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Progress:
    """A summary of the learning state at one point in time."""

    total_items: int
    new_items: int
    reviewed_items: int
    due_reviews: int
    total_lapses: int


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _validate_tags(tags: Iterable[str]) -> frozenset[str]:
    if isinstance(tags, str):
        raise ValidationError("tags must be a collection of strings, not a string")
    result = tuple(tags)
    if not result:
        raise ValidationError("tags must not be empty")
    for tag in result:
        require_text(tag, "tag")
    return frozenset(result)


class LearningSession:
    """Guides a learner through due reviews first and new items second.

    ``max_reviews`` optionally limits how many cards are reviewed before
    ``next_card`` returns None. ``tags`` optionally restricts ``next_card`` to
    items with at least one of the given tags. ``clock`` returns the current time as a
    timezone-aware datetime. Replace it to get reproducible results in tests.
    """

    def __init__(
        self,
        items: Iterable[LearningItem],
        states: Iterable[ReviewState] = (),
        *,
        max_reviews: int | None = None,
        tags: Iterable[str] | None = None,
        parameters: RepetitionParameters = DEFAULT_PARAMETERS,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._items = {item.id: item for item in validate_items(items)}
        given = {s.item_id: s for s in validate_states(self._items.values(), states)}
        self._states = {
            item_id: given.get(item_id, ReviewState(item_id)) for item_id in self._items
        }
        if max_reviews is not None:
            require_int(max_reviews, "max_reviews", minimum=1)
        self._remaining_reviews = max_reviews
        self._tags = None if tags is None else _validate_tags(tags)
        self._parameters = parameters
        self._clock = clock
        self._current_id: str | None = None
        self._answer_revealed = False
        self._undo_state: ReviewState | None = None

    @property
    def items(self) -> tuple[LearningItem, ...]:
        """All learning items in their original order."""
        return tuple(self._items.values())

    @property
    def states(self) -> tuple[ReviewState, ...]:
        """The review state of every item, in item order."""
        return tuple(self._states.values())

    def add_items(self, items: Iterable[LearningItem]) -> None:
        """Add new items. Nothing is added if any ID is already in use."""
        new_items = tuple(items)
        validate_items((*self.items, *new_items))
        for item in new_items:
            self._items[item.id] = item
            self._states[item.id] = ReviewState(item.id)

    def remove_item(self, item_id: str) -> None:
        """Remove an item together with its review state."""
        if item_id not in self._items:
            raise ValidationError(f"unknown item id: {item_id!r}")
        del self._items[item_id], self._states[item_id]
        if self._current_id == item_id:
            self._current_id = None
            self._answer_revealed = False
        if self._undo_state and self._undo_state.item_id == item_id:
            self._undo_state = None

    def next_card(self) -> Card | None:
        """Return the next card, or None if nothing is due or the limit is reached.

        The same card is returned until it has been reviewed.
        """
        if self._current_id is None:
            self._current_id = self._select_next_id()
            self._answer_revealed = False
        if self._current_id is None:
            return None
        return self._card(self._current_id)

    def reveal_answer(self) -> str:
        """Return the answer to the current card."""
        item_id = self._require_current_id()
        self._answer_revealed = True
        return self._items[item_id].answer

    def review(self, rating: Rating) -> ReviewState:
        """Record a self-assessment and schedule the next review."""
        item_id = self._require_current_id()
        if not self._answer_revealed:
            raise SessionError("reveal the answer before rating the card")
        state = next_state(self._states[item_id], rating, self._now(), self._parameters)
        self._undo_state = self._states[item_id]
        self._states[item_id] = state
        if self._remaining_reviews is not None:
            self._remaining_reviews -= 1
        self._current_id = None
        self._answer_revealed = False
        return state

    def undo_review(self) -> Card:
        """Take back the most recent review so that the card can be rated again.

        The card becomes the current one, with its answer already revealed. Only
        one review can be undone, and only within the same session object.
        """
        if self._undo_state is None:
            raise SessionError("there is no review to undo")
        item_id = self._undo_state.item_id
        self._states[item_id] = self._undo_state
        self._undo_state = None
        if self._remaining_reviews is not None:
            self._remaining_reviews += 1
        self._current_id = item_id
        self._answer_revealed = True
        return self._card(item_id)

    def due(self) -> tuple[ReviewState, ...]:
        """Return reviews that are due now, including overdue ones."""
        return due_reviews(self.states, self._now())

    def overdue(self) -> tuple[ReviewState, ...]:
        """Return reviews whose scheduled time has passed."""
        return overdue_reviews(self.states, self._now())

    def forecast(self, days: int = 7) -> tuple[ForecastDay, ...]:
        """List scheduled reviews for the next days, starting today (UTC)."""
        return forecast_reviews(self.states, self._now(), days)

    def study_plan(
        self, *, days: int, max_new_per_day: int, review_only_days: int = 0
    ) -> StudyPlan:
        """Spread the remaining new items over days, starting today (UTC).

        The last ``review_only_days`` of the plan are kept free of new items.
        The plan is a suggestion. ``next_card`` does not enforce it.
        """
        return create_study_plan(
            self.items,
            start=self._now(),
            days=days,
            max_new_per_day=max_new_per_day,
            review_only_days=review_only_days,
            states=self.states,
        )

    def preview_study_plan(
        self, *, days: int, max_new_per_day: int, review_only_days: int = 0
    ) -> StudyPlan:
        """Return the study plan including estimated future repetitions.

        The estimate assumes that every card is studied on its planned day and
        rated ``GOOD``. It does not change the session.
        """
        return preview_study_plan(
            self.items,
            start=self._now(),
            days=days,
            max_new_per_day=max_new_per_day,
            review_only_days=review_only_days,
            states=self.states,
            parameters=self._parameters,
        )

    def progress(self) -> Progress:
        """Summarize the current learning state."""
        states = self.states
        new = sum(state.is_new for state in states)
        return Progress(
            total_items=len(states),
            new_items=new,
            reviewed_items=len(states) - new,
            due_reviews=len(self.due()),
            total_lapses=sum(state.lapses for state in states),
        )

    def to_json(self) -> str:
        """Export items, states and scheduled repetitions.

        A card that is open but not yet reviewed is not part of the export.
        """
        data = {
            "format_version": FORMAT_VERSION,
            "items": [item.to_dict() for item in self.items],
            "states": [state.to_dict() for state in self.states],
            "scheduled_repetitions": [
                {"item_id": entry["item_id"], "next_review": entry["next_review"]}
                for entry in map(ReviewState.to_dict, scheduled_reviews(self.states))
            ],
        }
        return json.dumps(data, indent=2, ensure_ascii=False)

    @classmethod
    def from_json(
        cls,
        text: str,
        *,
        max_reviews: int | None = None,
        tags: Iterable[str] | None = None,
        parameters: RepetitionParameters = DEFAULT_PARAMETERS,
        clock: Callable[[], datetime] = _utc_now,
    ) -> LearningSession:
        """Restore a session from exported data after validating it."""
        data = parse_json(text)
        check_fields(
            data,
            "session",
            required={"format_version", "items", "states", "scheduled_repetitions"},
        )
        version = data["format_version"]
        if type(version) is not int or version != FORMAT_VERSION:
            raise ValidationError("unsupported format_version")
        for name in ("items", "states", "scheduled_repetitions"):
            if not isinstance(data[name], list):
                raise ValidationError(f"{name} must be a JSON array")

        session = cls(
            [LearningItem.from_dict(entry) for entry in data["items"]],
            [ReviewState.from_dict(entry) for entry in data["states"]],
            max_reviews=max_reviews,
            tags=tags,
            parameters=parameters,
            clock=clock,
        )
        session._check_schedule(data["scheduled_repetitions"])
        return session

    def save(self, path: str | Path) -> None:
        """Write the exported session to a local UTF-8 file.

        An existing file is only replaced once the new one is complete.
        """
        path = Path(path)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(self.to_json(), encoding="utf-8")
        os.replace(temporary, path)

    @classmethod
    def load(
        cls,
        path: str | Path,
        *,
        max_reviews: int | None = None,
        tags: Iterable[str] | None = None,
        parameters: RepetitionParameters = DEFAULT_PARAMETERS,
        clock: Callable[[], datetime] = _utc_now,
    ) -> LearningSession:
        """Restore a session from a local UTF-8 file."""
        text = Path(path).read_text(encoding="utf-8")
        return cls.from_json(
            text,
            max_reviews=max_reviews,
            tags=tags,
            parameters=parameters,
            clock=clock,
        )

    def _now(self) -> datetime:
        return to_utc(self._clock(), "clock result")

    def _select_next_id(self) -> str | None:
        if self._remaining_reviews == 0:
            return None
        new = (state for state in self.states if state.is_new)
        for state in (*self.due(), *new):
            if self._tags is None or self._tags & set(self._items[state.item_id].tags):
                return state.item_id
        return None

    def _card(self, item_id: str) -> Card:
        item = self._items[item_id]
        return Card(id=item.id, question=item.question, tags=item.tags)

    def _require_current_id(self) -> str:
        if self._current_id is None:
            raise SessionError("call next_card() first")
        return self._current_id

    def _check_schedule(self, entries: list[Any]) -> None:
        """Require the exported schedule to agree with the review states."""
        found = []
        for entry in entries:
            check_fields(
                entry, "scheduled repetition", required={"item_id", "next_review"}
            )
            timestamp = parse_timestamp(entry["next_review"], "next_review")
            found.append((entry["item_id"], timestamp))
        expected = [(s.item_id, s.next_review) for s in scheduled_reviews(self.states)]
        if found != expected:
            raise ValidationError("scheduled_repetitions do not match the states")
