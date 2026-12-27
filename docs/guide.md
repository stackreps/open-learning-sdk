# User Guide

This guide covers the Python API and the command line. The examples build on each
other and can be run from top to bottom.

- [Learning items](#learning-items)
- [Sessions](#sessions)
- [Saving and restoring](#saving-and-restoring)
- [Changing a collection](#changing-a-collection)
- [Study plans](#study-plans)
- [Scheduling parameters](#scheduling-parameters)
- [Working without a session](#working-without-a-session)
- [Errors](#errors)
- [Command line](#command-line)
- [File formats](#file-formats)

## Learning items

A learning item has a unique ID, a question, an answer and optional tags.

```python
from stackreps_learning import LearningItem, items_from_csv, items_from_json

items = [
    LearningItem("vienna", "What is the capital of Austria?", "Vienna", ("geography",)),
    LearningItem("sodium", "What is the symbol for sodium?", "Na", ("chemistry",)),
]
items += items_from_json('[{"id": "seven", "question": "3 + 4?", "answer": "7"}]')
items += items_from_csv("id,question,answer,tags\nnine,4 + 5?,9,math|easy")
```

## Sessions

A session asks one question at a time. Due reviews come first, starting with the
most overdue one, followed by new items in their original order.

```python
from stackreps_learning import LearningSession, Rating

session = LearningSession(items)

card = session.next_card()  # question only, or None if nothing is due
answer = session.reveal_answer()
state = session.review(Rating.GOOD)
print(state.interval, state.next_review)
```

If a rating was a mistake, take it back and rate the card again. Only the most
recent review can be undone.

```python
session.undo_review()
session.review(Rating.HARD)
```

Limit a session to a number of reviews, or to items with at least one of the given
tags:

```python
short_session = LearningSession(items, max_reviews=20, tags=["geography", "math"])
```

These methods describe the current state:

```python
session.due()  # reviews that are due, including overdue ones
session.overdue()  # reviews whose time has passed
session.forecast(days=7)  # known reviews for the next days
print(session.progress())  # totals for new, reviewed and due items
```

## Saving and restoring

```python
session.save("progress.json")
session = LearningSession.load("progress.json")
```

`to_json()` and `from_json()` do the same with strings. Session limits, tag filters
and custom parameters are not stored, so pass them again when you load a session.

## Changing a collection

```python
session.add_items([LearningItem("eleven", "5 + 6?", "11")])
session.remove_item("seven")  # also removes its review state
```

## Study plans

A study plan spreads new items evenly over the available days. The preview also
estimates future repetitions, assuming that every item is studied on its planned
day and rated `GOOD`.

```python
plan = session.study_plan(days=14, max_new_per_day=10)
preview = session.preview_study_plan(days=14, max_new_per_day=10, review_only_days=4)

for day in preview.days:
    print(day.day, day.new_item_ids, day.review_item_ids)

if not preview.has_sufficient_capacity:
    print("Did not fit:", preview.unassigned_item_ids)
```

- `max_new_per_day` limits new items only. Repetitions are added on top.
- `review_only_days` keeps the last days free of new items, so that late items can
  still be repeated within the plan.
- Plans are suggestions. `next_card()` does not enforce them.

## Scheduling parameters

The defaults are experimental. Change them with `RepetitionParameters`:

```python
from datetime import timedelta

from stackreps_learning import RepetitionParameters

parameters = RepetitionParameters(
    good_interval=timedelta(days=2),
    good_factor=1.8,
    maximum_interval=timedelta(days=180),
)
session = LearningSession(items, parameters=parameters)
```

| Parameter          | Default    | Used for                             |
| ------------------ | ---------- | ------------------------------------ |
| `again_interval`   | 10 minutes | every failed review                  |
| `hard_interval`    | 1 day      | first successful review              |
| `good_interval`    | 3 days     | first successful review              |
| `easy_interval`    | 5 days     | first successful review              |
| `hard_factor`      | 1.2        | later successful reviews             |
| `good_factor`      | 2.0        | later successful reviews             |
| `easy_factor`      | 3.0        | later successful reviews             |
| `minimum_interval` | 10 minutes | lower limit for all intervals        |
| `maximum_interval` | 365 days   | upper limit for all intervals        |

## Working without a session

The building blocks are plain functions, so you can keep learning states in your
own storage. All times must be timezone-aware and are converted to UTC.

```python
from datetime import datetime, timezone

from stackreps_learning import ReviewState, due_reviews, next_state

now = datetime(2030, 1, 1, tzinfo=timezone.utc)
state = next_state(ReviewState("vienna"), Rating.GOOD, now)
print(due_reviews([state], now + timedelta(days=3)))
```

For reproducible tests, pass your own clock to a session:

```python
session = LearningSession(items, clock=lambda: now)
```

## Errors

- `ValidationError`, a `ValueError`, reports invalid content, files or parameters.
- `SessionError`, a `RuntimeError`, reports steps in the wrong order, such as rating
  a card before its answer was revealed.

## Command line

Study cards from a file and keep your progress:

```shell
stackreps-learning study cards.csv --progress progress.json
```

Add `--limit 20` to stop after 20 reviews, or `--tag math` to study one topic. Press
Ctrl+C to stop at any time. With `--progress`, every completed review is already
saved.

You can edit the card file later. Changed cards keep their progress as long as their
ID stays the same. Cards that you delete from the file remain in the progress file.

Preview the workload:

```shell
stackreps-learning plan cards.csv --progress progress.json --days 30 --new-per-day 5
```

If the command is not on your `PATH`, use `python -m stackreps_learning` instead.

## File formats

Card files use UTF-8. A JSON file contains a list of items:

```json
[
  {
    "id": "vienna",
    "question": "What is the capital of Austria?",
    "answer": "Vienna",
    "tags": ["geography"]
  }
]
```

A CSV file needs a header row. `tags` is optional, and several tags are separated
with `|`. Semicolons work as column separators too.

```csv
id,question,answer,tags
vienna,What is the capital of Austria?,Vienna,geography|europe
```

Progress files are written by the SDK and contain the items, their review states and
the scheduled repetitions. They are checked for consistency when loaded.
