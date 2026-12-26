"""Review one card from start to finish."""

from stackreps_learning import LearningItem, LearningSession, Rating

items = [
    LearningItem(
        id="1",
        question="What is Active Recall?",
        answer="Retrieving information from memory.",
    ),
    LearningItem(
        id="2",
        question="What is Spaced Repetition?",
        answer="Reviewing information at spaced intervals.",
    ),
]

session = LearningSession(items)
card = session.next_card()

if card:
    print(card.question)
    input("Think about your answer and press Enter...")
    print(session.reveal_answer())

    result = session.review(Rating.GOOD)
    print("Next review:", result.next_review)
