"""Puts the parts together: from the lines of a log to everything that the user gets to see."""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from why_ci_failed.kinds import Kind, guess_kind
from why_ci_failed.locate import LIMIT, Clues, Place, best_starts, find_place, look_for_clues
from why_ci_failed.log import Line, shorten
from why_ci_failed.model import ModelError
from why_ci_failed.question import (
    INSTRUCTIONS,
    SCHEMA,
    Answer,
    InvalidAnswerError,
    Question,
    ask_about,
    invented_names,
    read_answer,
)

LONGEST_SENTENCE = 300
CONTEXT = 5
"""So many lines are shown before and after the ones that a model has chosen. Chosen on the tuning
part, where three were too few for some logs."""
OTHER_PLACES = 2
WORTH_A_LOOK = 1.9
"""On the tuning part, no second or third guess with a lower score was the right one."""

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
    """The lines that explain the failure, by number. The others are context. The rules only find
    where the explanation starts, so for them it's one line."""
    sentence: str
    kind: Kind
    sure: bool
    elsewhere: list[Line]
    """Where to look next if this isn't it."""
    by_model: bool
    how: str
    """How the lines were found, for the user."""
    invented: Sequence[str] = ()
    """Names in the sentence of the model that the log doesn't have. The sentence is left out."""


def explain(log: list[Line], model: Answers | None) -> Explanation:
    return explain_step(look_for_clues(log), model)


def explain_step(clues: Clues, model: Answers | None) -> Explanation:
    place = find_place(clues)
    if model is None:
        return from_rules(clues, place, "none is set up")
    question = ask_about(clues)
    try:
        text = model.answer(INSTRUCTIONS, question.text, SCHEMA)
        return from_model(clues, place, question, read_answer(text, question), model.name)
    except (ModelError, InvalidAnswerError) as error:
        return from_rules(clues, place, str(error))


def from_rules(clues: Clues, place: Place, why_no_model: str) -> Explanation:
    lines = between(clues.step, place.first, place.last)
    reason = [line.message for line in between(lines, place.start, place.last)]
    says = "The log says" if clues.report is not None else "This line looks most like the reason"
    return Explanation(
        command=clues.command,
        lines=lines,
        first=place.start,
        last=place.start,
        sentence=shorten(f"{says}: {headline(reason)}", LONGEST_SENTENCE),
        kind=guess_kind(clues.command, reason),
        sure=place.sure,
        elsewhere=other_places(clues, lines),
        by_model=False,
        how=f"These lines were found without a language model, because {why_no_model}. "
        "The explanation seems to start at the marked line.",
    )


def from_model(
    clues: Clues, place: Place, question: Question, answer: Answer, name: str
) -> Explanation:
    lines = between(clues.step, answer.first_line - CONTEXT, answer.last_line + CONTEXT)[:LIMIT]
    last = min(answer.last_line, lines[-1].number)
    how = f"The language model {name} chose these lines."
    if question.removed_secrets:
        how += f" Texts that look like secrets were taken out before: {question.removed_secrets}."
    sentence = answer.sentence
    invented = invented_names(sentence, question)
    if invented:
        how += f" Its sentence was left out, because the log has no “{invented[0]}”."
        chosen = between(lines, answer.first_line, last)
        sentence = f"The log says: {headline([line.message for line in chosen])}"
    return Explanation(
        command=clues.command,
        lines=lines,
        first=answer.first_line,
        last=last,
        sentence=shorten(sentence, LONGEST_SENTENCE),
        kind=answer.kind,
        # Two methods that work in different ways rarely make the same mistake.
        sure=answer.sure and answer.first_line <= place.last and place.first <= last,
        elsewhere=other_places(clues, lines),
        by_model=True,
        how=how,
        invented=invented,
    )


def between(lines: Iterable[Line], first: int, last: int) -> list[Line]:
    return [line for line in lines if first <= line.number <= last]


def headline(reason: Iterable[str]) -> str:
    """The first line that says more than "Failures:"."""
    texts = [
        text.strip() for text in reason if not COUNT_OR_HEADING.fullmatch(text[:LONGEST_SENTENCE])
    ]
    # "cart.hs:94:10: Warning:" needs the next line to make sense.
    end = 2 if texts and texts[0].endswith(":") else 1
    return " ".join(texts[:end]).strip(" =_#-●✖✗×")


def other_places(clues: Clues, shown: Iterable[Line]) -> list[Line]:
    """The best guess of the rules, if the model chose something else, and other good guesses."""
    known = {line.text for line in shown}
    best, *others = best_starts(clues)
    places = []
    for i in [best, *(i for i in others if clues.scores[i] >= WORTH_A_LOOK)]:
        if clues.step[i].text not in known:
            places.append(clues.step[i])
            known.add(clues.step[i].text)
    return places[:OTHER_PLACES]
