"""The methods without a language model. Each one returns the numbers of the lines it shows."""

import re
from collections.abc import Callable, Sequence

from why_ci_failed.locate import LIMIT, Clues, around, best_starts, find_place
from why_ci_failed.log import Line

ERROR_WORD = re.compile(r"(?i)\b(?:error|errors|fail|fails|failed|failure|fatal|exception)\b")
HARMLESS = re.compile(r"(?i)\b(?:0|no) (?:errors?|failures?|failed)\b|(?:errors?|failures?): 0\b")

Method = Callable[[list[Line], Clues], Sequence[int]]


def end_of_log(log: list[Line], _: Clues) -> Sequence[int]:
    return numbers(log[-LIMIT:])


def last_error_word(log: list[Line], _: Clues) -> Sequence[int]:
    """What a search for "error" from the end of the log finds first."""
    for i in reversed(range(len(log))):
        if ERROR_WORD.search(log[i].text) and not HARMLESS.search(log[i].text):
            return numbers(log[around(i, len(log))])
    return numbers(log[-LIMIT:])


def end_of_failed_step(_: list[Line], clues: Clues) -> Sequence[int]:
    return numbers(clues.step[-LIMIT:])


def keyword_rules(_: list[Line], clues: Clues) -> Sequence[int]:
    """The first report of a well-known tool in the failed step, or else the end of the step."""
    if clues.report is None:
        return numbers(clues.step[-LIMIT:])
    return numbers(clues.step[around(clues.report, len(clues.step))])


def classifier_only(_: list[Line], clues: Clues) -> Sequence[int]:
    best = max(range(len(clues.step)), key=clues.scores.__getitem__)
    return numbers(clues.step[around(best, len(clues.step))])


def rules_then_classifier(_: list[Line], clues: Clues) -> Sequence[int]:
    """What the tool does without a language model."""
    place = find_place(clues)
    return range(place.first, place.last + 1)


def half_a_screen(_: list[Line], clues: Clues) -> Sequence[int]:
    """The same, for a fair comparison with a model that shows less."""
    return numbers(clues.step[around(best_starts(clues)[0], len(clues.step), LIMIT // 2)])


def numbers(lines: list[Line]) -> list[int]:
    return [line.number for line in lines]


METHODS: dict[str, Method] = {
    "Last 30 lines of the log": end_of_log,
    "Last line with an error word": last_error_word,
    "Last 30 lines of the failed step": end_of_failed_step,
    "Keyword rules in the failed step": keyword_rules,
    "Line classifier in the failed step": classifier_only,
    "Keyword rules, then line classifier": rules_then_classifier,
    "The same, but at most 15 lines": half_a_screen,
}
