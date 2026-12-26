"""Puts the parts together: from the lines of a log to everything that the user gets to see."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol

from why_ci_failed.kinds import Kind, guess_kind
from why_ci_failed.locate import LIMIT, Clues, Place, best_starts, find_place, look_for_clues
from why_ci_failed.log import Line
from why_ci_failed.model import ModelError
from why_ci_failed.question import (
    INSTRUCTIONS,
    SCHEMA,
    InvalidAnswerError,
    ask_about,
    invented_names,
    read_answer,
)

CONTEXT = 3
"""So many lines are shown before and after the ones that a model has chosen."""
OTHER_PLACES = 3

COUNT_OR_HEADING = re.compile(
    r"(?i)\W*(?:(?:there (?:was|were) )?\d* ?(?:failures?|errors?|failing|failed tests?))?\W*"
)


class Answers(Protocol):
    """A language model, or something that remembers its answers."""

    @property
    def name(self) -> str: ...

    def answer(self, instructions: str, question: str, schema: Mapping[str, object]) -> str: ...


@dataclass(frozen=True)
class Explanation:
    command: str
    """The command that failed. Empty if the log doesn't say."""
    lines: list[Line]
    """What is shown: the lines that explain the failure, and some context."""
    first: int
    last: int
    """The lines that explain the failure, by number. The others are context."""
    sentence: str
    kind: Kind
    sure: bool
    elsewhere: list[Line]
    """Where to look next if this isn't it."""
    model: str | None
    """The name of the language model that chose the lines. None if the rules did."""
    note: str
    """Why no model was asked, or what was wrong with its answer."""
    removed_secrets: int
    """So many texts were taken out before the model got to see the lines."""


def explain(log: list[Line], model: Answers | None) -> Explanation:
    clues = look_for_clues(log)
    guess = find_place(clues)
    if model is None:
        return from_rules(clues, guess, "No language model is set up.")

    question = ask_about(clues)
    try:
        answer = read_answer(model.answer(INSTRUCTIONS, question.text, SCHEMA), question)
    except (ModelError, InvalidAnswerError) as error:
        return from_rules(clues, guess, f"{error}.", question.removed_secrets)

    top = clues.step[0].number
    first_shown = max(top, answer.first_line - CONTEXT)
    lines = clues.step[first_shown - top :][:LIMIT]
    lines = [line for line in lines if line.number <= answer.last_line + CONTEXT]
    last = min(answer.last_line, lines[-1].number)
    invented = invented_names(answer.sentence, question)
    return Explanation(
        command=clues.command,
        lines=lines,
        first=answer.first_line,
        last=last,
        sentence=headline(between(lines, answer.first_line, last)) if invented else answer.sentence,
        kind=answer.kind,
        # Two methods that work in different ways rarely make the same mistake.
        sure=answer.sure and answer.first_line <= guess.last and guess.first <= last,
        elsewhere=other_places(clues, lines),
        model=model.name,
        note=f"The sentence of the model was left out, because the log has no “{invented[0]}”."
        if invented
        else "",
        removed_secrets=question.removed_secrets,
    )


def from_rules(clues: Clues, place: Place, note: str, removed_secrets: int = 0) -> Explanation:
    lines = between(clues.step, place.first, place.last)
    reason = between(lines, place.start, place.last)
    return Explanation(
        command=clues.command,
        lines=lines,
        first=place.start,
        last=place.last,
        sentence=headline(reason),
        kind=guess_kind(
            clues.command,
            (line.text for line in reason),
            is_test_report=clues.report is not None,
        ),
        sure=place.sure,
        elsewhere=other_places(clues, lines),
        model=None,
        note=note,
        removed_secrets=removed_secrets,
    )


def between(lines: Iterable[Line], first: int, last: int) -> list[Line]:
    return [line for line in lines if first <= line.number <= last]


def headline(lines: Iterable[Line]) -> str:
    """The first line that says more than "Failures:", as a stand-in for a sentence."""
    text = next((line.text for line in lines if not COUNT_OR_HEADING.fullmatch(line.text)), "")
    return f"The log says: {text.strip(' =_*#-●✖✗×')}"


def other_places(clues: Clues, shown: Iterable[Line]) -> list[Line]:
    numbers = {line.number for line in shown}
    starts = (clues.step[i] for i in best_starts(clues))
    return [line for line in starts if line.text and line.number not in numbers][:OTHER_PLACES]
