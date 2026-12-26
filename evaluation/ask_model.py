"""Asks the language model about logs of LogChunks, and scores the tool with its answers.

GEMINI_API_KEY=... python -m evaluation.ask_model tuning
GEMINI_API_KEY=... python -m evaluation.ask_model final

The answers are in evaluation/answers, so a second run asks nothing and needs no key. A run that was
interrupted goes on where it stopped.
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from evaluation.labels import LabelledLog, read_labelled_logs
from evaluation.measure import interval
from evaluation.methods import half_a_screen
from evaluation.saved_answers import Pace, SavedAnswers, UnfinishedError
from evaluation.score import RESULTS, TABLE_HEAD, Result, judge, share, summary, table_row
from evaluation.split import one_per_repository, read_split
from evaluation.train import cross_validated_clues
from why_ci_failed.explain import Answers, Explanation, explain_step
from why_ci_failed.locate import Clues, look_for_clues
from why_ci_failed.model import GEMINI_MODEL, Model, settings_from_environment

ANSWERS = Path(__file__).with_name("answers")
TIME_LIMIT = 180
WAITS = (10, 30, 60)


WITH_MODEL = "With the language model"
WITHOUT = "Without"
WITHOUT_SHORT = "Without, at most 15 lines"
"""For a fair comparison, because a model shows fewer lines."""


@dataclass(frozen=True)
class Outcome:
    log: LabelledLog
    found: Explanation
    results: Mapping[str, Result]
    """By method."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("part", choices=["tuning", "final"])
    parser.add_argument("--logs", type=int, default=100, help="ask only about the first logs")
    parser.add_argument("--requests", type=int, default=120, help="stop after so many requests")
    parser.add_argument("--per-minute", type=float, default=14)
    arguments = parser.parse_args()

    settings = settings_from_environment()
    pace = Pace(arguments.per_minute, arguments.requests)
    model = SavedAnswers(
        ANSWERS / f"{arguments.part}.jsonl",
        settings.name if settings else GEMINI_MODEL,
        Model(settings, TIME_LIMIT, WAITS, pace) if settings else None,
    )
    logs, clues = read_part(arguments.part)
    logs = logs[: arguments.logs]
    outcomes: list[Outcome] = []
    for log in logs:
        try:
            outcomes.append(try_out(log, clues[log.name], model))
        except UnfinishedError as error:
            done = f"{len(outcomes)} of {len(logs)} logs are done"
            sys.exit(f"Unfinished, because {error}. {done}, after {pace.used} requests.")
        print(f"{len(outcomes)} of {len(logs)}: {log.name}", file=sys.stderr)
    print(f"Requests, with further tries: {pace.used}", file=sys.stderr)

    results = {"model": model.name} | score(outcomes)
    text = json.dumps(results, indent=1, ensure_ascii=False) + "\n"
    (RESULTS / f"model-{arguments.part}.json").write_text(text, encoding="utf-8", newline="\n")


def read_part(part: str) -> tuple[list[LabelledLog], Mapping[str, Clues]]:
    split = read_split()
    logs = {log.name: log for log in read_labelled_logs(split[part])}
    if part == "tuning":
        chosen = one_per_repository(logs)
        clues = cross_validated_clues(list(logs.values()))
    else:
        chosen = split["final_sample"]
        clues = {name: look_for_clues(logs[name].lines) for name in chosen}
    return [logs[name] for name in chosen], clues


def try_out(log: LabelledLog, clues: Clues, model: Answers) -> Outcome:
    found = explain_step(clues, model)
    shown = {
        WITH_MODEL: numbers(found),
        WITHOUT: numbers(explain_step(clues, None)),
        WITHOUT_SHORT: half_a_screen(log.lines, clues),
    }
    return Outcome(log, found, {name: judge(log, lines) for name, lines in shown.items()})


def numbers(found: Explanation) -> list[int]:
    return [line.number for line in found.lines]


def score(outcomes: Sequence[Outcome]) -> dict[str, object]:
    methods = {
        name: summary([outcome.results[name] for outcome in outcomes])
        for name in (WITH_MODEL, WITHOUT, WITHOUT_SHORT)
    }
    print(TABLE_HEAD)
    for name, result in methods.items():
        print(table_row(name, result))

    figures = {
        "gain_of_the_model": {
            f"over: {name}": gain(outcomes, name) for name in (WITHOUT, WITHOUT_SHORT)
        },
        "confidence": {
            name: confidence([outcome for outcome in outcomes if outcome.found.sure == sure])
            for name, sure in (("sure", True), ("not sure", False))
        },
        "refused_answers": sum(not outcome.found.by_model for outcome in outcomes),
        "left_out_sentences": sum(bool(outcome.found.invented) for outcome in outcomes),
    }
    print(json.dumps(figures, indent=1))
    return {"methods": methods} | figures | {"logs": [details(outcome) for outcome in outcomes]}


def gain(outcomes: Sequence[Outcome], other: str) -> dict[str, float]:
    gains = [
        (
            outcome.log.repository,
            outcome.results[WITH_MODEL].solved - outcome.results[other].solved,
        )
        for outcome in outcomes
    ]
    low, high = interval(gains)
    return {
        "gain": round(sum(gain for _, gain in gains) / len(gains), 3),
        "interval_from": round(low, 3),
        "interval_to": round(high, 3),
    }


def confidence(outcomes: Sequence[Outcome]) -> dict[str, float]:
    right = [outcome.results[WITH_MODEL].solved for outcome in outcomes]
    return {"logs": len(right), "solved": share(right)} if right else {"logs": 0}


def details(outcome: Outcome) -> dict[str, object]:
    found = outcome.found
    return {
        "log": outcome.log.name,
        "solved": outcome.results[WITH_MODEL].solved,
        "solved_without": outcome.results[WITHOUT].solved,
        "lines": [found.first, found.last],
        "kind": found.kind,
        "sure": found.sure,
        "sentence": found.sentence,
        "how": found.how,
    }


if __name__ == "__main__":
    main()
