"""The methods without a language model. Each one returns the numbers of the lines it shows."""

import re
from collections.abc import Callable, Sequence

from evaluation.labels import LabelledLog
from evaluation.measure import LIMIT
from why_ci_failed.locate import Clues, find_place, screen_around

ERROR_WORD = re.compile(r"(?i)\b(?:error|errors|fail|fails|failed|failure|fatal|exception)\b")
HARMLESS = re.compile(r"(?i)\b(?:0|no) (?:errors?|failures?|failed)\b|(?:errors?|failures?): 0\b")

Method = Callable[[LabelledLog, Clues], Sequence[int]]


def end_of_log(log: LabelledLog, _: Clues) -> Sequence[int]:
    return numbers_until(len(log.lines))


def last_error_word(log: LabelledLog, _: Clues) -> Sequence[int]:
    """What a search for "error" from the end of the log finds first."""
    for line in reversed(log.lines):
        if ERROR_WORD.search(line.text) and not HARMLESS.search(line.text):
            return numbers_around(line.number, len(log.lines))
    return numbers_until(len(log.lines))


def end_of_failed_step(_: LabelledLog, clues: Clues) -> Sequence[int]:
    return numbers_until(clues.step[-1].number)


def keyword_rules(_: LabelledLog, clues: Clues) -> Sequence[int]:
    """The first report of a known test runner in the failed step, or else the end of the step."""
    last = clues.step[-1].number
    if clues.report is None:
        return numbers_until(last)
    return numbers_around(clues.step[clues.report].number, last)


def classifier_only(_: LabelledLog, clues: Clues) -> Sequence[int]:
    best = max(range(len(clues.step)), key=clues.scores.__getitem__)
    return numbers_around(clues.step[best].number, clues.step[-1].number)


def rules_then_classifier(_: LabelledLog, clues: Clues) -> Sequence[int]:
    """What the tool does without a language model."""
    place = find_place(clues)
    return range(place.first, place.last + 1)


def numbers_until(last: int) -> range:
    return range(max(1, last - LIMIT + 1), last + 1)


def numbers_around(start: int, end: int) -> range:
    first, last = screen_around(start, end)
    return range(first, last + 1)


METHODS: dict[str, Method] = {
    "Last 30 lines of the log": end_of_log,
    "Last line with an error word": last_error_word,
    "Last 30 lines of the failed step": end_of_failed_step,
    "Keyword rules in the failed step": keyword_rules,
    "Line classifier in the failed step": classifier_only,
    "Keyword rules, then line classifier": rules_then_classifier,
}
