"""The main measure. It was fixed before any method was adjusted.

A log counts as solved if a method shows at most 30 lines of it, context included, and these contain
at least half of the labelled lines. For labels of more than ten lines, five labelled lines are
enough.

- 30 lines fit on one screen. Without a limit, showing the whole log would always win.
- Half, because the borders of a label are a matter of taste: one person starts a stack trace at the
  name of the test, another one at the error.
- Five are enough, because a tenth of the labels is longer than 79 lines. Those are long stack
  traces and lists of failed tests, and a few lines from them already show the problem.

The stricter measure, "the whole label is shown", is reported next to it.
"""

import random
from collections import defaultdict
from collections.abc import Collection, Sequence
from math import ceil

LIMIT = 30
ENOUGH = 5


def solved(labels: Sequence[set[int]], shown: Collection[int]) -> bool:
    return len(shown) <= LIMIT and enough_shown(labels, shown)


def enough_shown(labels: Sequence[set[int]], shown: Collection[int]) -> bool:
    """A label that is in the log more than once counts at every place, as it's the same text."""
    return any(len(label.intersection(shown)) >= lines_needed(label) for label in labels)


def lines_needed(label: set[int]) -> int:
    return min(ceil(len(label) / 2), ENOUGH)


def whole_label_shown(labels: Sequence[set[int]], shown: Collection[int]) -> bool:
    return len(shown) <= LIMIT and any(label.issubset(shown) for label in labels)


def interval(results: Sequence[tuple[str, float]], rounds: int = 10_000) -> tuple[float, float]:
    """The 95% interval of the mean, for pairs of a repository and a value.

    The value is 1 for a solved log and 0 for another one, or the difference of two methods.

    Whole repositories are drawn, because logs of one repository often fail in the same way.
    """
    by_repository = defaultdict(list)
    for repository, value in results:
        by_repository[repository].append(value)
    groups = [(sum(group), len(group)) for _, group in sorted(by_repository.items())]
    draw = random.Random(0)
    shares = []
    for _ in range(rounds):
        drawn = draw.choices(groups, k=len(groups))
        shares.append(sum(total for total, _ in drawn) / sum(size for _, size in drawn))
    shares.sort()
    return shares[int(0.025 * rounds)], shares[int(0.975 * rounds)]
