"""Trains the line classifier on the tuning part and writes its weights into the package.

python -m evaluation.train

The classifier learns where the label starts, not which lines belong to it: the first line of an
explanation looks alike in many projects, while its other lines can be anything.
"""

import json
import random
from collections import defaultdict
from collections.abc import Sequence

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from evaluation.labels import LabelledLog, read_labelled_logs
from evaluation.split import read_split
from why_ci_failed.classifier import WEIGHTS, features
from why_ci_failed.locate import Clues
from why_ci_failed.runners import first_failed_test
from why_ci_failed.step import failed_step

FIRST_LINES = 2
"""So many lines at the start of a label count as its start."""
LAST_LINES_OF_STEP = 100
OTHER_LINES = 200
"""How many lines are taken from a step as examples of lines that explain nothing."""
ENOUGH_REPOSITORIES = 8
"""Features that fewer repositories have are left out, because they would be learned by heart."""
PENALTY = 3000.0
"""Strong, because the logs come from 40 repositories only."""

Features = list[set[str]]


def step_features(log: LabelledLog) -> Features:
    return list(features([line.text for line in failed_step(log.lines).lines]))


def train(logs: Sequence[LabelledLog], all_features: Sequence[Features]) -> dict[str, float]:
    draw = random.Random(0)
    examples: Features = []
    is_start: list[bool] = []
    importance: list[float] = []
    for log, found in zip(logs, all_features, strict=True):
        # Every log counts the same, however long its step is.
        for lines, label in zip(example_lines(log, draw), (True, False), strict=True):
            if not lines:
                continue
            examples += [found[i] for i in lines]
            is_start += [label] * len(lines)
            importance += [1 / len(lines)] * len(lines)

    vectorizer = CountVectorizer(analyzer=list, vocabulary=common_features(logs, all_features))
    model = LogisticRegression(alpha=PENALTY, max_iter=1000)
    sample_weight = np.array(importance) * len(importance) / sum(importance)
    model.fit(vectorizer.transform(examples), is_start, sample_weight=sample_weight)
    names = vectorizer.get_feature_names_out()
    return {str(n): round(float(w), 4) for n, w in zip(names, model.coef_[0], strict=True)}


def example_lines(log: LabelledLog, draw: random.Random) -> tuple[list[int], list[int]]:
    """Positions in the failed step: starts of the label, and lines outside of it.

    Both are empty when the label isn't in the step.
    """
    step = failed_step(log.lines).lines
    starts: list[int] = []
    others = set(range(len(step)))
    for label in log.labels:
        inside = [i for i, line in enumerate(step) if line.number in label]
        if inside:
            starts += inside[:FIRST_LINES]
            others.difference_update(range(inside[0], inside[-1] + 1))
    if not starts or not others:
        return [], []
    at_the_end = [i for i in others if i >= len(step) - LAST_LINES_OF_STEP]
    elsewhere = sorted(others.difference(at_the_end))
    drawn = draw.sample(elsewhere, min(OTHER_LINES, len(elsewhere)))
    return starts, sorted(at_the_end + drawn)


def common_features(logs: Sequence[LabelledLog], all_features: Sequence[Features]) -> list[str]:
    repositories = defaultdict(set)
    for log, found in zip(logs, all_features, strict=True):
        for name in set[str]().union(*found):
            repositories[name].add(log.repository)
    return sorted(n for n, where in repositories.items() if len(where) >= ENOUGH_REPOSITORIES)


def cross_validated_clues(logs: Sequence[LabelledLog]) -> dict[str, Clues]:
    """The clues for every log, with weights that were trained on other repositories."""
    all_features = [step_features(log) for log in logs]
    result = {}
    folds = GroupKFold(10).split(logs, groups=[log.repository for log in logs])
    for training, held_out in folds:
        weights = train([logs[i] for i in training], [all_features[i] for i in training])
        for i in held_out:
            step = failed_step(logs[i].lines)
            scores = [sum(weights.get(name, 0.0) for name in found) for found in all_features[i]]
            report = first_failed_test([line.text for line in step.lines])
            result[logs[i].name] = Clues(step.command, step.lines, scores, report)
    return result


def main() -> None:
    logs = read_labelled_logs(read_split()["tuning"])
    weights = train(logs, [step_features(log) for log in logs])
    WEIGHTS.write_text(json.dumps(weights, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(weights)} weights to {WEIGHTS.name}")


if __name__ == "__main__":
    main()
