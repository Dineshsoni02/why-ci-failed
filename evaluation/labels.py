"""Reads the labels of LogChunks and finds them in the logs.

A label is one continuous piece of the log: the first place that describes why the build failed.
The label files don't say where in the log it was, and they lost some characters, such as the escape
byte of colour codes. So label and log are compared by their letters and digits only.
"""

import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from evaluation.download import DATA

NOT_LETTER_OR_DIGIT = re.compile(r"[\W_]+")


@dataclass(frozen=True)
class Label:
    log: str
    """Path below logs/, such as Python/nvbn@thefuck/failed/530361507.log"""
    places: tuple[tuple[int, ...], ...]
    """The labelled lines, for every place where the log has this text. The first is the label.
    Lines without a letter or digit are left out, because nobody misses a row of dashes."""

    @property
    def repository(self) -> str:
        return self.log.split("/")[1]

    @property
    def path(self) -> Path:
        return DATA / "logs" / self.log


def read_labels() -> list[Label]:
    labels = []
    for file in sorted((DATA / "build-failure-reason").rglob("*.xml")):
        for example in ET.parse(file).iter("Example"):
            log = example.findtext("Log", "")
            text = (DATA / "logs" / log).read_bytes().decode("utf-8", "replace")
            places = find_places(text, example.findtext("Chunk", ""))
            if not places:
                raise ValueError(f"The labelled text is not in {log}")
            labels.append(Label(log, places))
    return sorted(labels, key=lambda label: label.log)


def find_places(log: str, label: str) -> tuple[tuple[int, ...], ...]:
    """The line numbers of the labelled text, for each place where the log has it."""
    squeezed_lines = [NOT_LETTER_OR_DIGIT.sub("", line) for line in log.split("\n")]
    starts = []
    length = 0
    for line in squeezed_lines:
        starts.append(length)
        length += len(line)
    haystack = "".join(squeezed_lines)
    needle = NOT_LETTER_OR_DIGIT.sub("", label)

    places = []
    at = haystack.find(needle) if needle else -1
    while at >= 0:
        first = bisect_right(starts, at)
        last = bisect_right(starts, at + len(needle) - 1)
        places.append(tuple(n for n in range(first, last + 1) if squeezed_lines[n - 1]))
        at = haystack.find(needle, at + len(needle))
    return tuple(places)
