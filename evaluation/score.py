"""Scores the methods without a language model and writes evaluation/results/<part>.json.

python -m evaluation.score tuning   # cross-validated by repository
python -m evaluation.score final
"""

import argparse
import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from evaluation.labels import LabelledLog, read_labelled_logs
from evaluation.measure import enough_shown, interval, solved, whole_label_shown
from evaluation.methods import METHODS
from evaluation.split import read_split
from evaluation.train import cross_validated_clues
from why_ci_failed.locate import Clues, candidates, find_place, look_for_clues
from why_ci_failed.log import Line

RESULTS = Path(__file__).with_name("results")
Numbers = dict[str, float]


@dataclass(frozen=True)
class Result:
    repository: str
    solved: bool
    whole_label: bool
    lines_shown: int


def judge(log: LabelledLog, shown: Collection[int]) -> Result:
    return Result(
        log.repository,
        solved(log.labels, shown),
        whole_label_shown(log.labels, shown),
        len(shown),
    )


def summary(results: Sequence[Result]) -> Numbers:
    low, high = interval([(result.repository, result.solved) for result in results])
    return {
        "logs": len(results),
        "solved": share([result.solved for result in results]),
        "interval_from": round(low, 3),
        "interval_to": round(high, 3),
        "whole_label_shown": share([result.whole_label for result in results]),
        "median_lines_shown": median(result.lines_shown for result in results),
    }


def share(values: Sequence[bool]) -> float:
    return round(sum(values) / len(values), 3)


TABLE_HEAD = """\
| Method | Solved | 95% interval | Whole label shown | Lines shown (median) |
|---|---|---|---|---|"""


def table_row(name: str, numbers: Numbers) -> str:
    return (
        f"| {name} | {numbers['solved']:.1%} "
        f"| {numbers['interval_from']:.0%} to {numbers['interval_to']:.0%} "
        f"| {numbers['whole_label_shown']:.1%} | {numbers['median_lines_shown']:g} |"
    )


def score(logs: Sequence[LabelledLog], clues: Mapping[str, Clues]) -> dict[str, object]:
    print(TABLE_HEAD)
    methods = {}
    for name, method in METHODS.items():
        methods[name] = summary([judge(log, method(log.lines, clues[log.name])) for log in logs])
        print(table_row(name, methods[name]))

    figures = {
        "confidence of the tool": confidence(logs, clues),
        "parts": {
            "whole log": reach(logs, {log.name: log.lines for log in logs}),
            "failed step": reach(logs, {log.name: clues[log.name].step for log in logs}),
            "candidates": reach(logs, {log.name: candidates(clues[log.name]) for log in logs}),
        },
    }
    print(json.dumps(figures, indent=1))
    return {"methods": methods} | figures | {"mistakes of the tool": mistakes(logs, clues)}


def confidence(logs: Sequence[LabelledLog], clues: Mapping[str, Clues]) -> dict[str, Numbers]:
    """How often the tool is right when it says that it's sure, and when it doesn't."""
    groups: dict[str, list[bool]] = {"sure": [], "not sure": []}
    for log in logs:
        place = find_place(clues[log.name])
        groups["sure" if place.sure else "not sure"].append(solved(log.labels, place.shown))
    return {name: {"logs": len(right), "solved": share(right)} for name, right in groups.items()}


def mistakes(logs: Sequence[LabelledLog], clues: Mapping[str, Clues]) -> dict[str, list[str]]:
    """The logs that the tool doesn't solve, by where the label is."""
    groups: dict[str, list[str]] = {"label outside the failed step": [], "label in the step": []}
    for log in logs:
        step = clues[log.name].step
        if not solved(log.labels, find_place(clues[log.name]).shown):
            inside = enough_shown(log.labels, {line.number for line in step})
            groups["label in the step" if inside else "label outside the failed step"].append(
                log.name
            )
    return groups


def reach(logs: Sequence[LabelledLog], parts: Mapping[str, list[Line]]) -> Numbers:
    """How often a part of the log has enough labelled lines. A choice from it can't do better."""
    enough = [enough_shown(log.labels, {line.number for line in parts[log.name]}) for log in logs]
    return {
        "median_lines": median(len(parts[log.name]) for log in logs),
        "has_enough_labelled_lines": share(enough),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=["tuning", "final"])
    part = parser.parse_args().part

    split = read_split()
    if part == "tuning":
        logs = read_labelled_logs(split["tuning"])
        results = {"tuning part": score(logs, cross_validated_clues(logs))}
    else:
        logs = read_labelled_logs(split["final"])
        clues = {log.name: look_for_clues(log.lines) for log in logs}
        sample = [log for log in logs if log.name in split["final_sample"]]
        results = {}
        for name, chosen in (("final part", logs), ("sample of the final part", sample)):
            print(f"\n{name}, {len(chosen)} logs\n")
            results[name] = score(chosen, clues)

    RESULTS.mkdir(exist_ok=True)
    text = json.dumps(results, indent=1) + "\n"
    (RESULTS / f"{part}.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
