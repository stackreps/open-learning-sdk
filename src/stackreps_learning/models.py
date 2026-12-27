"""Core data structures: learning items, ratings and review state."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any


class ValidationError(ValueError):
    """Raised when learning content, review state or parameters are invalid."""


class Rating(Enum):
    """The learner's self-assessment after seeing the answer."""

    AGAIN = "again"
    HARD = "hard"
    GOOD = "good"
    EASY = "easy"


@dataclass(frozen=True)
class LearningItem:
    """A question and answer pair supplied by the developer or learner."""

    id: str
    question: str
    answer: str
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("id", "question", "answer"):
            require_text(getattr(self, name), name)
        if not isinstance(self.tags, (list, tuple)):
            raise ValidationError("tags must be a list or tuple of strings")
        for tag in self.tags:
            require_text(tag, "tag")
        object.__setattr__(self, "tags", tuple(self.tags))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "id": self.id,
            "question": self.question,
            "answer": self.answer,
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: Any) -> LearningItem:
        """Create an item from untrusted, JSON-compatible data."""
        check_fields(
            data,
            "learning item",
            required={"id", "question", "answer"},
            optional={"tags"},
        )
        return cls(**data)


@dataclass(frozen=True)
class ReviewState:
    """Review history of one item, kept separate from its content.

    ``repetitions`` counts successful reviews since the last failed one.
    ``lapses`` counts all failed reviews. An item that has never been
    reviewed has a zero interval and no review timestamps.
    """

    item_id: str
    repetitions: int = 0
    interval: timedelta = timedelta(0)
    last_review: datetime | None = None
    next_review: datetime | None = None
    lapses: int = 0

    def __post_init__(self) -> None:
        require_text(self.item_id, "item_id")
        require_int(self.repetitions, "repetitions")
        require_int(self.lapses, "lapses")
        if not isinstance(self.interval, timedelta):
            raise ValidationError("interval must be a timedelta")

        if self.last_review is None and self.next_review is None:
            if self.repetitions or self.lapses or self.interval:
                raise ValidationError("an unreviewed item cannot have review history")
            return
        if self.last_review is None or self.next_review is None:
            raise ValidationError("last_review and next_review must be set together")

        object.__setattr__(self, "last_review", to_utc(self.last_review, "last_review"))
        object.__setattr__(self, "next_review", to_utc(self.next_review, "next_review"))
        if self.interval <= timedelta(0) or self.interval.microseconds:
            raise ValidationError("interval must be a positive number of whole seconds")
        if self.next_review - self.last_review != self.interval:
            raise ValidationError("next_review must equal last_review plus interval")
        if not self.repetitions and not self.lapses:
            raise ValidationError("a reviewed item must have repetitions or lapses")

    @property
    def is_new(self) -> bool:
        """Whether the item has never been reviewed."""
        return self.last_review is None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible representation."""
        return {
            "item_id": self.item_id,
            "repetitions": self.repetitions,
            "interval_seconds": int(self.interval.total_seconds()),
            "last_review": self.last_review.isoformat() if self.last_review else None,
            "next_review": self.next_review.isoformat() if self.next_review else None,
            "lapses": self.lapses,
        }

    @classmethod
    def from_dict(cls, data: Any) -> ReviewState:
        """Create a state from untrusted, JSON-compatible data."""
        check_fields(
            data,
            "review state",
            required={
                "item_id",
                "repetitions",
                "interval_seconds",
                "last_review",
                "next_review",
                "lapses",
            },
        )
        require_int(data["interval_seconds"], "interval_seconds")
        try:
            interval = timedelta(seconds=data["interval_seconds"])
        except OverflowError as error:
            raise ValidationError("interval_seconds is too large") from error
        return cls(
            item_id=data["item_id"],
            repetitions=data["repetitions"],
            interval=interval,
            last_review=parse_timestamp(data["last_review"], "last_review"),
            next_review=parse_timestamp(data["next_review"], "next_review"),
            lapses=data["lapses"],
        )


def validate_items(items: Iterable[LearningItem]) -> tuple[LearningItem, ...]:
    """Return the items as a tuple, rejecting wrong types and duplicate IDs."""
    result = tuple(items)
    seen: set[str] = set()
    for item in result:
        if not isinstance(item, LearningItem):
            raise ValidationError("items must contain only LearningItem objects")
        if item.id in seen:
            raise ValidationError(f"duplicate item id: {item.id!r}")
        seen.add(item.id)
    return result


def items_from_json(text: str) -> tuple[LearningItem, ...]:
    """Read learning items from a JSON array of item objects."""
    data = parse_json(text)
    if not isinstance(data, list):
        raise ValidationError("learning items must be a JSON array")
    return validate_items(LearningItem.from_dict(entry) for entry in data)


def items_from_csv(text: str) -> tuple[LearningItem, ...]:
    """Read learning items from CSV text with a header row.

    The columns ``id``, ``question`` and ``answer`` are required. The optional
    ``tags`` column separates several tags with ``|``. Columns may be separated
    by commas or, as in some spreadsheet exports, by semicolons.
    """
    text = text.removeprefix("\ufeff")
    header = text.partition("\n")[0]
    delimiter = ";" if ";" in header and "," not in header else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    items = []
    try:
        columns = [column.strip() for column in next(reader, [])]
        check_fields(
            dict.fromkeys(columns),
            "CSV header",
            required={"id", "question", "answer"},
            optional={"tags"},
        )
        if len(set(columns)) != len(columns):
            raise ValidationError("CSV header has duplicate columns")
        for row in reader:
            if not row:
                continue
            if len(row) != len(columns):
                raise ValidationError("wrong number of columns")
            values = dict(zip(columns, row, strict=True))
            tags = values.pop("tags", "").split("|")
            items.append(
                LearningItem(**values, tags=tuple(t.strip() for t in tags if t.strip()))
            )
    except (ValidationError, csv.Error) as error:
        raise ValidationError(f"CSV line {reader.line_num}: {error}") from error
    return validate_items(items)


def items_to_json(items: Iterable[LearningItem]) -> str:
    """Write learning items as a JSON array."""
    data = [item.to_dict() for item in validate_items(items)]
    return json.dumps(data, indent=2, ensure_ascii=False)


# Validation helpers shared by the other modules.


def parse_json(text: str) -> Any:
    """Parse JSON, reporting every malformed document as a ValidationError."""
    try:
        return json.loads(text)
    except (ValueError, RecursionError) as error:
        raise ValidationError("input is not valid JSON") from error


def check_fields(
    data: Any,
    name: str,
    required: set[str],
    optional: frozenset[str] | set[str] = frozenset(),
) -> None:
    """Require a JSON object with exactly the expected fields."""
    if not isinstance(data, Mapping):
        raise ValidationError(f"{name} must be a JSON object")
    missing = required - data.keys()
    if missing:
        raise ValidationError(f"{name} is missing fields: {sorted(missing)}")
    unknown = data.keys() - required - optional
    if unknown:
        raise ValidationError(f"{name} has unknown fields: {sorted(unknown, key=str)}")


def require_text(value: Any, name: str) -> None:
    """Require a string that is not empty or only whitespace."""
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")


def require_int(value: Any, name: str, minimum: int = 0) -> None:
    """Require an integer of at least ``minimum``; booleans are rejected."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValidationError(f"{name} must be an integer of at least {minimum}")


def to_utc(value: Any, name: str) -> datetime:
    """Convert a timezone-aware datetime to UTC; naive values are rejected."""
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValidationError(f"{name} must be a timezone-aware datetime")
    try:
        return value.astimezone(timezone.utc)
    except OverflowError as error:
        raise ValidationError(f"{name} is out of range") from error


def parse_timestamp(value: Any, name: str) -> datetime | None:
    """Parse an ISO 8601 timestamp with a UTC offset, or None."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be an ISO 8601 string or null")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise ValidationError(f"{name} is not a valid ISO 8601 timestamp") from error
    return to_utc(parsed, name)
