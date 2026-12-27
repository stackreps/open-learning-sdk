# Stackreps Open Learning SDK

**Building the foundations for the future of learning.**

[![Tests](https://github.com/stackreps/open-learning-sdk/actions/workflows/tests.yml/badge.svg)](https://github.com/stackreps/open-learning-sdk/actions/workflows/tests.yml)
![Version 0.1.0a1](https://img.shields.io/badge/version-0.1.0a1-blue)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Status: early alpha](https://img.shields.io/badge/status-early%20alpha-orange)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

*Early Alpha · v0 · Under Development*

The Stackreps Open Learning SDK is an initiative by Stackreps GmbH, an Austrian
educational technology startup working towards making evidence-based learning
methods more accessible.

Our goal is to provide developers, researchers, educators and educational
institutions with lightweight and reusable tools for implementing effective
learning experiences.

We are starting with two fundamental learning principles: **Active Recall** and
**Spaced Repetition**. You bring the learning content, and the SDK decides what
to review and when.

## Experience Stackreps Today

While this SDK is still in its earliest development stage, our commercial
learning platform is already available. Explore AI-generated learning materials,
flashcards, quizzes and personalized learning experiences.

**[Try Stackreps](https://study.stackreps.com)** ·
[Visit our Website](https://www.stackreps.com)

The Stackreps learning platform and this SDK are independently implemented
products.

## Current Development Status

This project is in its first experimental alpha stage. The initial version
intentionally provides a limited set of foundational learning utilities. The
implementation is incomplete, APIs may change and breaking changes should be
expected.

We are publishing early to encourage community feedback, collaboration and
continuous improvement.

## Available Features

- **Learning items:** questions and answers with optional tags, validated on
  creation
- **Active Recall sessions:** show the question, reveal the answer on request,
  then rate your recall as `AGAIN`, `HARD`, `GOOD` or `EASY`
- **Spaced Repetition:** transparent review intervals with configurable
  parameters
- **Scheduling:** due and overdue reviews, optional session limits and a forecast
  for upcoming days
- **Study plans:** new items spread evenly over the available days, with a clear
  report of anything that does not fit
- **Plan preview:** an estimate of future repetitions, assuming every card is
  rated `GOOD`
- **Progress and storage:** learning state per item, with validated JSON import
  and export

Everything runs locally and offline. There are no runtime dependencies, accounts,
API keys or telemetry.

## Installation

You need Python 3.11 or newer and Git. The package is not available on PyPI yet,
so install it from this repository:

```shell
git clone https://github.com/stackreps/open-learning-sdk.git
cd open-learning-sdk
python -m pip install .
```

## Quick Start

```python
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
```

`next_card()` returns overdue and due reviews first, then new items. It returns
`None` when nothing is due right now.

Save and restore a session:

```python
session.save("progress.json")
session = LearningSession.load("progress.json")
```

Spread new items over several days:

```python
plan = session.study_plan(days=10, max_new_per_day=10)

for day in plan.days:
    print(day.day, day.review_item_ids, day.new_item_ids)

print(plan.unassigned_item_ids)  # items that did not fit
```

Before any card has been rated, a plan only contains the first appearance of new
items. Preview the repetitions that are likely to follow:

```python
preview = session.preview_study_plan(days=30, max_new_per_day=10)

for day in preview.days:
    print(day.day, len(day.new_item_ids), "new,", len(day.review_item_ids), "reviews")
```

The preview assumes that every card is studied on its planned day and rated
`GOOD`. Your real ratings will change the dates.

More examples from the repository:

```shell
python examples/quickstart.py
python examples/interactive_learning.py
python examples/study_distribution.py
```

## How Scheduling Works

The rules are deliberately simple. All default values are experimental and can be
changed with `RepetitionParameters`.

| Rating | First successful review | Later successful reviews |
| ------ | ----------------------- | ------------------------ |
| `HARD` | 1 day                   | previous interval × 1.2  |
| `GOOD` | 3 days                  | previous interval × 2    |
| `EASY` | 5 days                  | previous interval × 3    |

- `AGAIN` schedules the item in 10 minutes and resets its count of successful
  repetitions. The next successful review uses the "first successful review"
  interval again.
- Intervals stay between 10 minutes and 365 days.
- `next_review = time of review + interval`, always in UTC.

Current limitations: ratings are self-assessed, the rules treat every learner the
same, and sessions do not enforce study plans. Days in plans and forecasts are
UTC calendar days.

## Scientific Background

Our development is inspired by established research on retrieval practice
(Active Recall), the spacing effect (Spaced Repetition) and long-term knowledge
retention:

- Cepeda, N. J., Pashler, H., Vul, E., Wixted, J. T., & Rohrer, D. (2006).
  Distributed practice in verbal recall tasks: A review and quantitative
  synthesis. *Psychological Bulletin, 132*(3), 354–380.
  <https://doi.org/10.1037/0033-2909.132.3.354>
- Roediger, H. L., & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory
  tests improves long-term retention. *Psychological Science, 17*(3), 249–255.
  <https://doi.org/10.1111/j.1467-9280.2006.01693.x>
- Karpicke, J. D., & Roediger, H. L. (2008). The critical importance of retrieval
  for learning. *Science, 319*(5865), 966–968.
  <https://doi.org/10.1126/science.1152408>
- Dunlosky, J., Rawson, K. A., Marsh, E. J., Nathan, M. J., & Willingham, D. T.
  (2013). Improving students' learning with effective learning techniques:
  Promising directions from cognitive and educational psychology. *Psychological
  Science in the Public Interest, 14*(1), 4–58.
  <https://doi.org/10.1177/1529100612453266>

A well-known early scheduling algorithm is SM-2, described by Piotr Wozniak in
[Application of a computer to improve the results obtained in working with the
SuperMemo method](https://super-memory.org/english/ol/sm2.htm). This SDK uses its
own simpler rules and does not implement SM-2.

These publications study learning principles, not this software. The SDK is an
experimental implementation, and its specific scheduling parameters have not yet
been independently scientifically validated.

## Roadmap

Version 0 covers the learning foundations: Active Recall, basic Spaced
Repetition, learning content distribution, review scheduling and learning state
management. See [ROADMAP.md](ROADMAP.md) for possible future directions.

## Supporting Our Development

As a young European educational technology startup, we are working towards making
effective learning technologies more accessible to the broader developer and
research community.

We are preparing an application for Anthropic's Claude for Open Source program to
accelerate the development, testing and documentation of this initiative. We hope
that this support will help us transform this early experimental SDK into a
valuable resource for developers, educators and researchers worldwide.

No sponsorship or official affiliation with Anthropic has been established.

## Contributing

We welcome feedback, ideas and contributions from developers, researchers and
educators. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first, and report
security concerns as described in [SECURITY.md](SECURITY.md).

## License

This SDK is available under the [MIT License](LICENSE).

The license covers the contents of this repository only. It does not grant rights
to the commercial Stackreps products or to Stackreps names, logos and trademarks.

## About Stackreps

Stackreps GmbH is an Austrian EdTech startup combining artificial intelligence
and learning science to help people learn more effectively.

**Help us build the technology behind how the next generation learns.**

<https://www.stackreps.com>
