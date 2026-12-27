import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from stackreps_learning import (
    LearningItem,
    LearningSession,
    Progress,
    Rating,
    RepetitionParameters,
    ReviewState,
    SessionError,
    ValidationError,
    items_from_csv,
    items_from_json,
    items_to_json,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2030, 1, 1, 12, 0, tzinfo=timezone.utc)
ITEMS = (
    LearningItem("a", "Question A", "Answer A", ("tag",)),
    LearningItem("b", "Question B", "Café B"),
)


class Clock:
    def __init__(self):
        self.now = NOW

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def answer(session, rating):
    card = session.next_card()
    session.reveal_answer()
    session.review(rating)
    return card.id


# Learning items


def test_create_item():
    item = LearningItem("a", "Question", "Answer", ["one", "two"])
    assert item.tags == ("one", "two")
    assert LearningItem.from_dict(item.to_dict()) == item
    assert LearningItem("a", "Question", "Answer").tags == ()


@pytest.mark.parametrize(
    "changes",
    [
        {"id": ""},
        {"question": "  "},
        {"answer": None},
        {"id": 1},
        {"tags": "tag"},
        {"tags": [""]},
        {"tags": [1]},
    ],
)
def test_invalid_item(changes):
    values = {"id": "a", "question": "Question", "answer": "Answer"} | changes
    with pytest.raises(ValidationError):
        LearningItem(**values)


def test_duplicate_ids_are_rejected():
    with pytest.raises(ValidationError, match="duplicate"):
        LearningSession([ITEMS[0], ITEMS[0]])


def test_items_json_round_trip():
    assert items_from_json(items_to_json(ITEMS)) == ITEMS


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[" * 200_000,
        "{}",
        "[1]",
        '[{"id": "a", "question": "Question"}]',
        '[{"id": "a", "question": "Q", "answer": "A", "extra": 1}]',
    ],
)
def test_invalid_items_json(text):
    with pytest.raises(ValidationError):
        items_from_json(text)


def test_items_from_csv():
    text = (
        "\ufeffid,question,answer,tags\r\n"
        'a,"One, two?","Line 1\nLine 2",x | y\r\n'
        "\r\n"
        "b,Question,Answer,\r\n"
    )
    assert items_from_csv(text) == (
        LearningItem("a", "One, two?", "Line 1\nLine 2", ("x", "y")),
        LearningItem("b", "Question", "Answer"),
    )
    assert items_from_csv("answer; id; question\nA, B;a;Q") == (
        LearningItem("a", "Q", "A, B"),
    )


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "missing fields"),
        ("id,question\na,Q", "missing fields"),
        ("id,question,answer,extra\na,Q,A,1", "unknown fields"),
        ("id,id,question,answer\na,a,Q,A", "duplicate columns"),
        ("id,question,answer\na,Q", "line 2: wrong number"),
        ("id,question,answer\na,Q,A,B", "line 2: wrong number"),
        ("id,question,answer\na,Q,A\nb,Q,", "line 3: answer must"),
        ('id,question,answer\na,Q,"A', "line 2"),
        ("id,question,answer\na,Q,A\na,Q,A", "duplicate item id"),
    ],
)
def test_invalid_items_csv(text, message):
    with pytest.raises(ValidationError, match=message):
        items_from_csv(text)


# Active Recall workflow


def test_empty_session(clock):
    session = LearningSession([], clock=clock)
    assert session.next_card() is None
    assert session.progress() == Progress(0, 0, 0, 0, 0)
    with pytest.raises(SessionError):
        session.reveal_answer()


def test_active_recall_workflow(clock):
    session = LearningSession(ITEMS, clock=clock)
    card = session.next_card()
    assert (card.id, card.question, card.tags) == ("a", "Question A", ("tag",))
    assert session.next_card() == card
    assert session.reveal_answer() == "Answer A"
    result = session.review(Rating.GOOD)
    assert result.next_review == NOW + timedelta(days=3)
    assert session.states[0] == result
    assert session.next_card().id == "b"


def test_answer_is_hidden_until_revealed(clock):
    session = LearningSession(ITEMS, clock=clock)
    card = session.next_card()
    assert not hasattr(card, "answer")
    assert "Answer A" not in repr(card)
    with pytest.raises(SessionError, match="reveal"):
        session.review(Rating.GOOD)


def test_reveal_does_not_carry_over_to_the_next_card(clock):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.GOOD)
    with pytest.raises(SessionError, match="next_card"):
        session.reveal_answer()
    session.next_card()
    with pytest.raises(SessionError, match="reveal"):
        session.review(Rating.GOOD)


def test_invalid_rating_keeps_the_card_open(clock):
    session = LearningSession(ITEMS, clock=clock)
    card = session.next_card()
    session.reveal_answer()
    with pytest.raises(ValidationError):
        session.review("good")
    assert session.next_card() == card
    session.review(Rating.GOOD)


def test_due_reviews_come_before_new_items(clock):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.AGAIN)
    clock.now += timedelta(minutes=10)
    assert [state.item_id for state in session.due()] == ["a"]
    assert session.overdue() == ()
    clock.now += timedelta(seconds=1)
    assert [state.item_id for state in session.overdue()] == ["a"]
    assert answer(session, Rating.GOOD) == "a"
    assert answer(session, Rating.GOOD) == "b"
    assert session.next_card() is None


def test_session_can_be_limited(clock):
    session = LearningSession(ITEMS, max_reviews=1, clock=clock)
    assert answer(session, Rating.GOOD) == "a"
    assert session.next_card() is None
    for limit in (0, -1, 1.5, True):
        with pytest.raises(ValidationError, match="max_reviews"):
            LearningSession(ITEMS, max_reviews=limit)


def test_session_can_be_restricted_to_tags(clock):
    session = LearningSession([*ITEMS[::-1]], tags=["tag", "other"], clock=clock)
    assert answer(session, Rating.AGAIN) == "a"
    assert session.next_card() is None
    clock.now += timedelta(hours=1)
    assert session.next_card().id == "a"

    restored = LearningSession.from_json(session.to_json(), tags=["x"], clock=clock)
    assert len(restored.items) == 2
    assert restored.next_card() is None
    for tags in ("tag", [], [""], [1]):
        with pytest.raises(ValidationError, match="tag"):
            LearningSession(ITEMS, tags=tags)


def test_add_items_keeps_progress(clock):
    session = LearningSession(ITEMS[:1], clock=clock)
    answer(session, Rating.GOOD)
    state = session.states[0]
    session.add_items(ITEMS[1:])
    assert session.items == ITEMS
    assert session.states == (state, ReviewState("b"))
    assert session.next_card().id == "b"


def test_add_items_is_all_or_nothing(clock):
    session = LearningSession(ITEMS[:1], clock=clock)
    with pytest.raises(ValidationError, match="duplicate"):
        session.add_items([ITEMS[1], ITEMS[0]])
    assert session.items == ITEMS[:1]


def test_remove_item(clock):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.GOOD)
    session.next_card()
    session.remove_item("b")
    assert session.items == ITEMS[:1]
    assert session.next_card() is None
    session.remove_item("a")
    assert session.states == ()
    with pytest.raises(SessionError, match="undo"):
        session.undo_review()
    with pytest.raises(ValidationError, match="unknown"):
        session.remove_item("a")


def test_undo_review(clock):
    session = LearningSession(ITEMS, max_reviews=1, clock=clock)
    before = session.states
    card = session.next_card()
    session.reveal_answer()
    session.review(Rating.EASY)
    assert session.next_card() is None

    assert session.undo_review() == card
    assert session.states == before
    assert session.review(Rating.HARD).interval == timedelta(days=1)
    assert session.next_card() is None


def test_undo_replaces_the_open_card_and_works_only_once(clock):
    session = LearningSession(ITEMS, clock=clock)
    with pytest.raises(SessionError, match="undo"):
        session.undo_review()
    answer(session, Rating.GOOD)
    assert session.next_card().id == "b"
    assert session.undo_review().id == "a"
    with pytest.raises(SessionError, match="undo"):
        session.undo_review()
    session.review(Rating.GOOD)
    assert session.next_card().id == "b"
    with pytest.raises(SessionError, match="reveal"):
        session.review(Rating.GOOD)


def test_progress_forecast_and_plan(clock):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.AGAIN)
    clock.now += timedelta(hours=1)
    assert session.progress() == Progress(
        total_items=2, new_items=1, reviewed_items=1, due_reviews=1, total_lapses=1
    )
    assert [day.item_ids for day in session.forecast(days=2)] == [("a",), ()]
    plan = session.study_plan(days=1, max_new_per_day=1)
    assert plan.days[0].review_item_ids == ("a",)
    assert plan.days[0].new_item_ids == ("b",)


def test_preview_uses_session_parameters_without_changing_the_session(clock):
    parameters = RepetitionParameters(good_interval=timedelta(days=2))
    session = LearningSession(ITEMS, parameters=parameters, clock=clock)
    before = session.to_json()
    preview = session.preview_study_plan(days=7, max_new_per_day=2)
    reviews = [day.review_item_ids for day in preview.days]
    # "a" starts on the first day and "b" on the second; intervals are 2, 4, ... days.
    assert reviews == [(), (), ("a",), ("b",), (), (), ("a",)]
    assert session.to_json() == before


def test_naive_clock_is_rejected():
    session = LearningSession(ITEMS, clock=lambda: datetime(2030, 1, 1))
    with pytest.raises(ValidationError, match="timezone-aware"):
        session.next_card()


def test_default_clock_uses_current_utc_time():
    session = LearningSession(ITEMS)
    before = datetime.now(timezone.utc)
    answer(session, Rating.GOOD)
    assert before <= session.states[0].last_review <= datetime.now(timezone.utc)


# Import and export


def test_save_and_restore(clock, tmp_path):
    session = LearningSession(ITEMS, clock=clock)
    clock.now += timedelta(microseconds=123)
    answer(session, Rating.HARD)
    path = tmp_path / "session.json"
    path.write_text("old", encoding="utf-8")
    session.save(path)
    assert list(tmp_path.iterdir()) == [path]

    restored = LearningSession.load(path, clock=clock)
    assert restored.items == session.items
    assert restored.states == session.states
    assert restored.next_card().id == "b"
    assert restored.to_json() == session.to_json()


def test_export_contains_scheduled_repetitions(clock):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.GOOD)
    assert json.loads(session.to_json())["scheduled_repetitions"] == [
        {"item_id": "a", "next_review": "2030-01-04T12:00:00+00:00"}
    ]


def change(*path, value):
    def apply(data):
        for key in path[:-1]:
            data = data[key]
        data[path[-1]] = value

    return apply


@pytest.mark.parametrize(
    "modify",
    [
        change("format_version", value=2),
        change("format_version", value=True),
        change("extra", value=1),
        change("items", value={}),
        change("states", value=[1]),
        change("states", 0, "item_id", value="unknown"),
        change("states", 1, "item_id", value="a"),
        change("states", 0, "repetitions", value=-1),
        change("states", 0, "repetitions", value=0),
        change("states", 0, "lapses", value=True),
        change("states", 0, "interval_seconds", value=1.5),
        change("states", 0, "interval_seconds", value=10**30),
        change("states", 0, "interval_seconds", value=60),
        change("states", 0, "last_review", value=None),
        change("states", 0, "last_review", value="yesterday"),
        change("states", 0, "last_review", value="2030-01-01T12:00:00"),
        change("states", 0, "last_review", value="0001-01-01T00:00:00+10:00"),
        change("states", 0, "last_review", value=5),
        change("states", 1, "lapses", value=1),
        change("scheduled_repetitions", value=[]),
        change("scheduled_repetitions", 0, "next_review", value=None),
    ],
)
def test_invalid_session_data_is_rejected(clock, modify):
    session = LearningSession(ITEMS, clock=clock)
    answer(session, Rating.GOOD)
    data = json.loads(session.to_json())
    modify(data)
    with pytest.raises(ValidationError):
        LearningSession.from_json(json.dumps(data))


def test_state_must_contain_whole_seconds():
    with pytest.raises(ValidationError, match="whole seconds"):
        ReviewState("a", 1, timedelta(seconds=1.5), NOW, NOW + timedelta(seconds=1.5))


# Documented examples


def run_example(name, *arguments, stdin=""):
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples" / name), *arguments],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_quickstart_example_matches_readme():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = re.search(r"```python\n(.*?)```", readme, re.DOTALL).group(1)
    source = (ROOT / "examples" / "quickstart.py").read_text(encoding="utf-8")
    assert source.split("\n\n", 1)[1] == block
    output = run_example("quickstart.py", stdin="\n")
    assert "Retrieving information from memory." in output
    assert "Next review:" in output


@pytest.mark.parametrize("name", ["README.md", "docs/guide.md"])
def test_documented_python_code_runs(name, monkeypatch, tmp_path):
    text = (ROOT / name).read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.DOTALL)
    assert blocks
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    namespace = {}
    for block in blocks:
        exec(block, namespace)


def test_interactive_example_saves_progress(tmp_path):
    state_file = str(tmp_path / "progress.json")
    output = run_example(
        "interactive_learning.py", state_file, stdin="\nx\n3\n\n4\n\n2\n\n1\n"
    )
    assert "Please enter a number" in output
    assert "Reviewed 4 of 4 items." in output
    assert "Question:" not in run_example("interactive_learning.py", state_file)


def test_distribution_example():
    output = run_example("study_distribution.py")
    assert output.count("10 new items") == 10
    assert "2030-01-04:  7 new,  8 reviews" in output
    assert "Not enough capacity for 20 items." in output
