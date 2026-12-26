"""Spread 100 new items over 10 study days."""

from datetime import datetime, timezone

from stackreps_learning import LearningItem, create_study_plan

items = [
    LearningItem(
        id=f"item-{number:03}",
        question=f"What is {number} + {number}?",
        answer=str(number + number),
    )
    for number in range(1, 101)
]
start = datetime(2030, 1, 1, tzinfo=timezone.utc)

plan = create_study_plan(items, start=start, days=10, max_new_per_day=10)
for study_day in plan.days:
    ids = study_day.new_item_ids
    print(f"{study_day.day}: {len(ids)} new items ({ids[0]} to {ids[-1]})")

# With less capacity, the items that do not fit are reported.
short_plan = create_study_plan(items, start=start, days=10, max_new_per_day=8)
if not short_plan.has_sufficient_capacity:
    print(f"Not enough capacity for {len(short_plan.unassigned_item_ids)} items.")
