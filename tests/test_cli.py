import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from stackreps_learning import LearningSession, items_from_csv, items_from_json
from stackreps_learning.cli import main

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
JSON_CARDS = str(EXAMPLES / "sample_cards.json")
CSV_CARDS = str(EXAMPLES / "sample_cards.csv")


@pytest.fixture
def type_in(monkeypatch):
    """Provide the learner's input; EOFError follows when it runs out."""

    def prepare(*lines):
        remaining = iter(lines)

        def fake_input(prompt=""):
            try:
                return next(remaining)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", fake_input)

    return prepare


def test_study_saves_and_resumes_progress(type_in, tmp_path, capsys):
    progress = tmp_path / "progress.json"
    command = ["study", JSON_CARDS, "--progress", str(progress)]

    type_in("", "x", "3", "", "4", "")
    assert main(command) == 0
    output = capsys.readouterr().out
    assert "Please enter a number from 1 to 4." in output
    assert "Stopped." in output
    states = LearningSession.load(progress).states
    assert [state.repetitions for state in states] == [1, 1, 0, 0]
    assert [state.interval.days for state in states[:2]] == [3, 5]

    type_in("", "3", "", "3")
    assert main(command) == 0
    assert "Done. Cards reviewed: 2" in capsys.readouterr().out
    assert LearningSession.load(progress).progress().reviewed_items == 4


def test_study_without_progress_file(type_in, capsys):
    type_in("", "3")
    assert main(["study", CSV_CARDS, "--limit", "1"]) == 0
    output = capsys.readouterr().out
    assert "Answer: Mercury" in output
    assert "Done. Cards reviewed: 1" in output


def test_study_by_tag(type_in, capsys):
    type_in("", "3")
    assert main(["study", CSV_CARDS, "--tag", "music"]) == 0
    assert "violin" in capsys.readouterr().out
    assert main(["study", CSV_CARDS, "--tag", "typo"]) == 1
    assert "no card has the tag 'typo'" in capsys.readouterr().err


def test_changed_card_file_updates_content_and_keeps_progress(type_in, tmp_path):
    cards = tmp_path / "cards.csv"
    progress = tmp_path / "progress.json"
    command = ["study", str(cards), "--progress", str(progress)]
    cards.write_text("id,question,answer\na,Q,A\nb,Q,B", encoding="utf-8")
    type_in("", "3", "", "3")
    assert main(command) == 0

    cards.write_text("id,question,answer\nc,Q,C\na,Q,Corrected", encoding="utf-8")
    type_in("", "4")
    assert main(command) == 0
    session = LearningSession.load(progress)
    assert [(i.id, i.answer) for i in session.items] == [
        ("a", "Corrected"),
        ("b", "B"),
        ("c", "C"),
    ]
    assert [s.interval for s in session.states] == [
        timedelta(days=3),
        timedelta(days=3),
        timedelta(days=5),
    ]


def test_plan(capsys):
    command = ["plan", JSON_CARDS, "--days", "5", "--new-per-day", "1"]
    assert main(command) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[1:] for line in lines[1:6]] == [
        ["1", "0", "1"],
        ["1", "0", "1"],
        ["1", "0", "1"],
        ["1", "1", "2"],
        ["0", "1", "1"],
    ]
    assert main([*command, "--review-only-days", "2"]) == 0
    assert "New cards that do not fit: 1" in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments",
    [
        ["study", "missing.json"],
        ["study", __file__],
        ["study", JSON_CARDS, "--limit", "0"],
        ["study", JSON_CARDS, "--progress", JSON_CARDS],
        ["plan", JSON_CARDS, "--days", "0"],
        ["plan", JSON_CARDS, "--days", "2", "--review-only-days", "2"],
    ],
)
def test_errors_are_reported_without_a_traceback(arguments, capsys):
    before = Path(JSON_CARDS).read_bytes()
    assert main(arguments) == 1
    assert capsys.readouterr().err.startswith("Error: ")
    assert Path(JSON_CARDS).read_bytes() == before


def test_run_as_module():
    result = subprocess.run(
        [sys.executable, "-m", "stackreps_learning", "plan", CSV_CARDS],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("Day (UTC)")


def test_sample_files_are_valid():
    assert len(items_from_json(Path(JSON_CARDS).read_text("utf-8"))) == 4
    assert len(items_from_csv(Path(CSV_CARDS).read_text("utf-8"))) == 3
