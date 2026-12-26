"""Finds the lines that explain a failure without a language model.

First the step that failed, then the start of the explanation in it: a report in the format of a
well-known tool, or else the line that the classifier likes best. The same clues decide what a
language model gets to see.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from why_ci_failed import classifier
from why_ci_failed.log import Line
from why_ci_failed.reports import first_report
from why_ci_failed.step import failed_step

LIMIT = 30
"""Never show more lines than fit on a screen."""
BEFORE = 6
"""Show some lines before the start as well, because the start may be a guess."""
AT_THE_END = 40
FOR_THE_MODEL = 150


@dataclass(frozen=True)
class Clues:
    command: str
    step: list[Line]
    scores: Sequence[float]
    """How much each line of the step looks like the start of the explanation."""
    report: int | None
    """The position of the first report in the step."""


@dataclass(frozen=True)
class Place:
    first: int
    last: int
    start: int
    """The line where the explanation seems to start. It's between first and last."""
    sure: bool

    @property
    def shown(self) -> range:
        return range(self.first, self.last + 1)


def look_for_clues(lines: list[Line]) -> Clues:
    step = failed_step(lines)
    texts = [line.text for line in step.lines]
    return Clues(step.command, step.lines, classifier.scores(texts), first_report(texts))


def find_place(clues: Clues) -> Place:
    start = best_starts(clues)[0]
    shown = clues.step[around(start, len(clues.step))]
    # A known report, or a step that is shown completely, leaves little room for a mistake.
    sure = clues.report is not None or len(clues.step) <= LIMIT
    return Place(shown[0].number, shown[-1].number, clues.step[start].number, sure)


def around(start: int, length: int, limit: int = LIMIT) -> slice:
    """A screen full of a step, as positions: mostly what follows the start."""
    last = min(start - BEFORE + limit, length)
    return slice(max(0, last - limit), last)


def best_starts(clues: Clues) -> list[int]:
    """Positions where the explanation may start, the best one first, and not close together."""
    ranking = sorted(range(len(clues.step)), key=lambda i: -clues.scores[i])
    if clues.report is not None:
        ranking.insert(0, clues.report)
    starts: list[int] = []
    covered: set[int] = set()
    for i in ranking:
        if i not in covered:
            starts.append(i)
            covered.update(range(i - BEFORE, i - BEFORE + LIMIT))
    return starts


def candidates(clues: Clues) -> list[Line]:
    """The lines that a language model may choose from: at most 150, without the blank ones.

    A short step is taken completely. From a long one, this takes its end and then the surroundings
    of the best starts, until there is no room for another one.
    """
    step = clues.step
    with_text = {i for i, line in enumerate(step) if line.text}
    if len(with_text) > FOR_THE_MODEL:
        chosen = set(range(len(step) - AT_THE_END, len(step)))
        for start in best_starts(clues):
            larger = chosen.union(range(len(step))[around(start, len(step))])
            if len(larger & with_text) > FOR_THE_MODEL:
                break
            chosen = larger
        with_text &= chosen
    return [step[i] for i in sorted(with_text)]
