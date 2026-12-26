import json

import pytest

from why_ci_failed.locate import Clues
from why_ci_failed.log import Line
from why_ci_failed.question import (
    LONGEST_LINE,
    InvalidAnswerError,
    Question,
    ask_about,
    invented_names,
    read_answer,
)

LINES = [
    "compiling",
    "",
    "src/cart.c:12: error: expected ';'",
    "    return total;",
    "make: *** [all]",
]


def clues(texts: list[str], command: str = "make") -> Clues:
    """A step whose first line is line 11."""
    step = [Line(number, text) for number, text in enumerate(texts, start=11)]
    return Clues(command, step, [0.0] * len(step), None)


@pytest.fixture
def question() -> Question:
    return ask_about(clues(LINES))


def answer(**changes: object) -> str:
    valid = {
        "first_line": 13,
        "last_line": 14,
        "sentence": "A semicolon is missing.",
        "kind": "build",
        "sure": True,
    }
    return json.dumps(valid | changes)


def test_model_gets_the_numbered_lines_without_blank_ones(question: Question) -> None:
    assert question.text == (
        "The step that failed: make\n"
        "\n"
        "11: compiling\n"
        "13: src/cart.c:12: error: expected ';'\n"
        "14:     return total;\n"
        "15: make: *** [all]"
    )


def test_model_gets_no_secrets_and_no_endless_lines() -> None:
    texts = ["x" * 5000, "export API_TOKEN=abcdef123", "denied"]
    asked = ask_about(clues(texts, "deploy --token abcdef123"))
    assert "abcdef123" not in asked.text
    assert asked.removed_secrets == 2
    assert asked.shown[11] == "x" * LONGEST_LINE


def test_valid_answer(question: Question) -> None:
    read = read_answer(answer(), question)
    assert (read.first_line, read.last_line, read.kind, read.sure) == (13, 14, "build", True)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "The build failed because of a missing semicolon.",
        "[]",
        "{}",
        answer(first_line="13"),
        answer(first_line=13.5),
        answer(kind="semicolon"),
        answer(sentence=None),
        answer(sure=None),
        answer(advice="Add a semicolon."),
    ],
)
def test_answer_in_another_form_is_invalid(question: Question, text: str) -> None:
    with pytest.raises(InvalidAnswerError, match="agreed form"):
        read_answer(text, question)


def test_answer_without_a_sentence_is_invalid(question: Question) -> None:
    with pytest.raises(InvalidAnswerError, match="didn't describe the failure"):
        read_answer(answer(sentence=" "), question)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"first_line": 10}, "chose line 10, which it had never seen"),
        ({"first_line": 12}, "chose line 12, which it had never seen"),
        ({"last_line": 16}, "chose line 16, which it had never seen"),
        ({"first_line": -1}, "chose line -1, which it had never seen"),
        ({"first_line": 15, "last_line": 13}, "ends before it starts"),
    ],
)
def test_lines_that_the_model_has_not_seen_are_invalid(
    question: Question, changes: dict[str, int], message: str
) -> None:
    with pytest.raises(InvalidAnswerError, match=message):
        read_answer(answer(**changes), question)


def test_range_ends_before_lines_that_were_left_out() -> None:
    long_step = clues([f"line {number}" for number in range(11, 1011)])
    asked = ask_about(long_step)
    gap = min(asked.left_out)
    assert gap - 1 in asked.shown
    read = read_answer(answer(first_line=gap - 2, last_line=1010), asked)
    assert (read.first_line, read.last_line) == (gap - 2, gap - 1)


@pytest.mark.parametrize(
    ("sentence", "invented"),
    [
        ("A semicolon is missing.", []),
        ("In `src/cart.c`, line 12 lacks a `;`.", []),
        ("`Make` stopped at `return  total`.", []),
        ("In `src/basket.c`, line 12 lacks a semicolon.", ["src/basket.c"]),
        ("There were 37 errors.", ["37"]),
    ],
)
def test_names_and_numbers_must_be_in_the_log(
    question: Question, sentence: str, invented: list[str]
) -> None:
    assert invented_names(sentence, question) == invented
