"""Study the sample cards in the terminal.

Pass a file name to keep your progress between runs:

    python examples/interactive_learning.py my_progress.json
"""

import sys
from pathlib import Path

from stackreps_learning import LearningSession, Rating, items_from_json

SAMPLE_CARDS = Path(__file__).with_name("sample_cards.json")
RATINGS = {
    "1": Rating.AGAIN,
    "2": Rating.HARD,
    "3": Rating.GOOD,
    "4": Rating.EASY,
}


def ask_rating() -> Rating:
    while True:
        choice = input("Rate your recall (1 again, 2 hard, 3 good, 4 easy): ").strip()
        if choice in RATINGS:
            return RATINGS[choice]
        print("Please enter a number from 1 to 4.")


def main() -> None:
    state_file = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if state_file and state_file.exists():
        session = LearningSession.load(state_file)
    else:
        session = LearningSession(items_from_json(SAMPLE_CARDS.read_text("utf-8")))

    while card := session.next_card():
        print(f"\nQuestion: {card.question}")
        input("Recall the answer, then press Enter...")
        print(f"Answer: {session.reveal_answer()}")
        result = session.review(ask_rating())
        print(f"Next review: {result.next_review:%Y-%m-%d %H:%M} UTC")
        if state_file:
            session.save(state_file)

    progress = session.progress()
    print("\nNothing else is due right now.")
    print(f"Reviewed {progress.reviewed_items} of {progress.total_items} items.")


if __name__ == "__main__":
    main()
