"""A small command line interface for studying and planning."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .models import (
    LearningItem,
    Rating,
    ValidationError,
    items_from_csv,
    items_from_json,
)
from .session import LearningSession

RATINGS = {
    "1": Rating.AGAIN,
    "2": Rating.HARD,
    "3": Rating.GOOD,
    "4": Rating.EASY,
}


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the command line interface and return its exit code."""
    options = _create_parser().parse_args(arguments)
    try:
        if options.command == "study":
            _study(options)
        else:
            _plan(options)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nStopped.")
    return 0


def _create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stackreps-learning",
        description="Study your own cards with Active Recall and Spaced Repetition.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("cards", type=Path, help="JSON or CSV file with your cards")
    common.add_argument(
        "--progress", type=Path, metavar="FILE", help="file that stores your progress"
    )

    study = commands.add_parser(
        "study", parents=[common], help="review the cards that are due"
    )
    study.add_argument(
        "--limit", type=int, metavar="N", help="stop after this many reviews"
    )
    study.add_argument(
        "--tag",
        action="append",
        metavar="TAG",
        help="only study cards with this tag (can be repeated)",
    )

    plan = commands.add_parser(
        "plan", parents=[common], help="preview the workload for the next days"
    )
    plan.add_argument("--days", type=int, default=14, metavar="N", help="default: 14")
    plan.add_argument(
        "--new-per-day",
        type=int,
        default=10,
        metavar="N",
        help="maximum number of new cards per day (default: 10)",
    )
    plan.add_argument(
        "--review-only-days",
        type=int,
        default=0,
        metavar="N",
        help="keep the last days free of new cards (default: 0)",
    )
    return parser


def _load_session(
    options: argparse.Namespace,
    limit: int | None = None,
    tags: list[str] | None = None,
) -> LearningSession:
    """Combine the card file with saved progress.

    The card file provides the current content. Cards that exist only in the
    saved progress are kept.
    """
    text = options.cards.read_text(encoding="utf-8-sig")
    is_csv = options.cards.suffix.lower() == ".csv"
    cards = items_from_csv(text) if is_csv else items_from_json(text)
    if options.progress is None or not options.progress.exists():
        return LearningSession(cards, max_reviews=limit, tags=tags)

    saved = LearningSession.load(options.progress)
    items: dict[str, LearningItem] = {item.id: item for item in (*saved.items, *cards)}
    return LearningSession(items.values(), saved.states, max_reviews=limit, tags=tags)


def _study(options: argparse.Namespace) -> None:
    session = _load_session(options, options.limit, options.tag)
    known_tags = {tag for item in session.items for tag in item.tags}
    for tag in options.tag or ():
        if tag not in known_tags:
            raise ValidationError(f"no card has the tag {tag!r}")

    count = 0
    while card := session.next_card():
        print(f"\nQuestion: {card.question}")
        input("Recall the answer, then press Enter...")
        print(f"Answer: {session.reveal_answer()}")
        state = session.review(_ask_rating())
        print(f"Next review: {state.next_review:%Y-%m-%d %H:%M} UTC")
        if options.progress:
            session.save(options.progress)
        count += 1

    print(f"\nDone. Cards reviewed: {count}")


def _ask_rating() -> Rating:
    while True:
        choice = input("How well did you recall it? 1 again, 2 hard, 3 good, 4 easy: ")
        if choice.strip() in RATINGS:
            return RATINGS[choice.strip()]
        print("Please enter a number from 1 to 4.")


def _plan(options: argparse.Namespace) -> None:
    preview = _load_session(options).preview_study_plan(
        days=options.days,
        max_new_per_day=options.new_per_day,
        review_only_days=options.review_only_days,
    )
    print("Day (UTC)   New  Reviews  Total")
    for day in preview.days:
        new, reviews = len(day.new_item_ids), len(day.review_item_ids)
        print(f"{day.day}  {new:3}  {reviews:7}  {new + reviews:5}")
    print("\nReviews are estimated, assuming that every card is rated GOOD.")
    if not preview.has_sufficient_capacity:
        print(f"New cards that do not fit: {len(preview.unassigned_item_ids)}")
