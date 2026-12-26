"""Divides the repositories into a tuning part and a final part, and writes split.json.

python -m evaluation.split

Everything is learned and adjusted on the tuning part. The final part is only for the final score.
No repository is in both, because logs of one repository often fail in the same way.
"""

import json
import random
from collections import defaultdict
from collections.abc import Iterable
from itertools import zip_longest
from pathlib import Path

from evaluation.download import DATA

SPLIT = Path(__file__).with_name("split.json")
SEED = 2026
SAMPLE = 100
"""How many logs of the final part the language model is asked about."""


def read_split() -> dict[str, list[str]]:
    """The repositories of the parts "tuning" and "final", and the logs of the "final_sample"."""
    split: dict[str, list[str]] = json.loads(SPLIT.read_text(encoding="utf-8"))
    return split


def make_split(logs: list[str]) -> dict[str, list[str]]:
    by_repository = defaultdict(list)
    for log in sorted(logs):
        by_repository[log.split("/")[1]].append(log)

    draw = random.Random(SEED)
    repositories = sorted(by_repository)
    draw.shuffle(repositories)
    half = len(repositories) // 2
    tuning, final = sorted(repositories[:half]), sorted(repositories[half:])

    # One log of every repository, then a second one of each, and so on until there are enough.
    shuffled = [draw.sample(by_repository[name], len(by_repository[name])) for name in final]
    draw.shuffle(shuffled)
    in_turns = [log for row in zip_longest(*shuffled) for log in row if log is not None]
    return {
        "tuning": tuning,
        "final": final,
        "final_sample": sorted(in_turns[:SAMPLE]),
    }


def one_per_repository(logs: Iterable[str]) -> list[str]:
    """One log of every repository, in a random order that is always the same."""
    by_repository = defaultdict(list)
    for log in sorted(logs):
        by_repository[log.split("/")[1]].append(log)
    draw = random.Random(SEED)
    chosen = [draw.choice(group) for _, group in sorted(by_repository.items())]
    return draw.sample(chosen, len(chosen))


def main() -> None:
    logs = [p.relative_to(DATA / "logs").as_posix() for p in (DATA / "logs").rglob("*.log")]
    split = make_split(logs)
    SPLIT.write_text(json.dumps(split, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {SPLIT.name}")


if __name__ == "__main__":
    main()
