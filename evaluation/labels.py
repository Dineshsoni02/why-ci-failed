"""Reads the labels of LogChunks and finds them in the logs.

A label is one continuous piece of the log: the first place that describes why the build failed.
The label files don't say where in the log it was, and they lost some characters, such as the escape
byte of colour codes. So label and log are compared by their letters and digits only.
"""

import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from collections.abc import Collection
from dataclasses import dataclass

from evaluation.download import DATA
from why_ci_failed.log import Line, decode, read_log

NOT_LETTER_OR_DIGIT = re.compile(r"[\W_]+")


@dataclass(frozen=True)
class LabelledLog:
    name: str
    """Path below logs/, such as Python/nvbn@thefuck/failed/530361507.log"""
    lines: list[Line]
    labels: list[set[int]]
    """The numbers of the labelled lines, once for every place where the log has the labelled text.
    Lines without a letter or digit are left out, because nobody misses a row of dashes."""

    @property
    def repository(self) -> str:
        return self.name.split("/")[1]


def read_labelled_logs(repositories: Collection[str]) -> list[LabelledLog]:
    logs = []
    for file in sorted((DATA / "build-failure-reason").rglob("*.xml")):
        if file.stem not in repositories:
            continue
        for example in ET.parse(file).iter("Example"):
            name = example.findtext("Log", "")
            data = (DATA / "logs" / name).read_bytes()
            lines = read_log(data)
            readable = {line.number for line in lines if NOT_LETTER_OR_DIGIT.sub("", line.text)}
            places = find_places(decode(data), example.findtext("Chunk", ""))
            labels = [readable.intersection(place) for place in places]
            if not labels or not all(labels):
                raise ValueError(f"The labelled text is not in {name}")
            logs.append(LabelledLog(name, lines, labels))
    return sorted(logs, key=lambda log: log.name)


def find_places(log: str, label: str) -> list[range]:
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
        places.append(range(first, last + 1))
        at = haystack.find(needle, at + len(needle))
    return places
