"""Says for every line of a failed step how much it looks like the start of the explanation.

This is a logistic regression over simple yes-or-no features. evaluation/train.py learns the
weights with scikit-learn. Here they are only added up, so the tool runs without scikit-learn.
"""

import json
import re
from collections import Counter
from collections.abc import Sequence
from functools import cache
from itertools import pairwise
from pathlib import Path

WEIGHTS = Path(__file__).with_name("classifier.json")
LONGEST = 300
"""Only this many characters of a line are looked at."""

SIGNS = {
    name: re.compile(pattern)
    for name, pattern in {
        # Words for a failure
        "error:": r"(?i)(?<![\w./-])error(?:\[\w+\])?\s*:",
        "error": r"(?i)\berrors?\b",
        "fatal": r"(?i)\bfatal\b",
        "fail": r"(?i)\bfail(?:ed|ures?|s|ing)?\b",
        "FAIL": r"\b(?:FAIL|FAILED|FAILURES?|ERRORS?)\b",
        "exception": r"\b[A-Z]\w*(?:Error|Exception|Failure)\b",
        "stack trace": r"^Traceback \(most|panicked at|rake aborted!|stack ?trace",
        "can't": r"(?i)\b(?:can(?:no|')t|could(?: not|n't)|unable to|unresolved|undefined|unknown"
        r"|unexpected|missing|invalid|not found|no such|illegal|denied|refused|aborted"
        r"|not in scope|mismatch)\b",
        "expected": r"(?i)\b(?:expected|actual|to equal|assert\w*|should)\b",
        "timeout": r"(?i)\btime(?:d )?-?out\b",
        "exit code": r"(?i)exit(?:ed)?(?: with)?(?: code| status)?:? \d",
        # Words for something harmless
        "warning": r"(?i)\bwarn(?:ing)?s?\b",
        "deprecated": r"(?i)deprecat",
        "no errors": r"(?i)\b(?:0|no) (?:errors?|failures?|failed|warnings?)"
        r"|(?:errors?|failures?|failed|fail)\s*[:=]\s*0\b",
        "passed": r"(?i)\b(?:pass(?:ed|ing)?|ok|success\w*|succeeded)\b|[✓√✔]",
        "progress": r"(?i)^\s*(?:get|fetch|download|install|unpack|sett?ing up|prepar|compil|build"
        r"|creat|updat|generat|copy|writ|select|load|resolv|extract|link|check|pull|clon|remote)",
        "percent": r"\d%",
        "duration": r"\d ?(?:ms|s|sec|seconds|min)\b",
        # What test runners, compilers and shells print
        "numbered": r"^\s*\d+\) ",
        "not ok": r"^not ok\b",
        "cross": r"[✖✗❌×✘]",
        "npm": r"npm ERR!",
        "make": r"^make(?:\[\d+\])?:",
        "summary": r"(?i)\b\d+ (?:tests?|specs?|examples?|assertions?|scenarios?|passing|passed"
        r"|failing|failed|pending|errors?|failures?|skipped|problems?)\b",
        "place": r"[\w./\\-]+\.\w{1,8}(?::|\(|, line |:in )\d+",
        "at": r"^\s+at \S",
        "File": r'^\s*File "',
        "command": r"^(?:\$|\+|>) ",
        "difference": r"^\s*[+-](?![+-]*\s*$)",
        "caret": r"^[\s|]*\^+",
        "diff": r"DIFF|^@@|^\+\+\+|^---",
        "ruler": r"^\s*[-=_*~#]{4,}",
        "heading": r"^\s*[-=_*~#]{3,}\s*\S.*[-=_*~#]{3,}\s*$",
        "url": r"https?://",
        "hash": r"\b[0-9a-f]{12,}\b",
        "blank": r"^\s*$",
    }.items()
}
# How far the surroundings of a line reach: from the line next to it to a screen away.
SURROUNDINGS = {
    "-1": (-1, -1),
    "-5": (-5, -2),
    "-20": (-20, -6),
    "+1": (1, 1),
    "+5": (2, 5),
    "+25": (6, 24),
}
WORD = re.compile(r"[^\W\d_]+|\d+|[^\w\s]|_")
DIGITS = re.compile(r"\d+")
DISTANCES = [2**power for power in range(11)]


def features(step: Sequence[str]) -> list[set[str]]:
    """The features of every line, given the lines of the whole step."""
    texts = [text[:LONGEST] for text in step]
    signs = [{name for name, sign in SIGNS.items() if sign.search(text)} for text in texts]
    shapes = [DIGITS.sub("0", text.strip()) for text in texts]
    repeated = Counter(shapes)
    indents = [len(text) - len(text.lstrip()) for text in texts]

    result = []
    for i, text in enumerate(texts):
        words = [DIGITS.sub("0", word.lower()) for word in WORD.findall(text)]
        found = {f"sign {name}" for name in signs[i]}
        found.update(f"word {word}" for word in words)
        found.update(f"words {one} {two}" for one, two in pairwise(words))
        for where, (start, end) in SURROUNDINGS.items():
            near = signs[max(0, i + start) : max(0, i + end + 1)]
            found.update(f"{where} {name}" for name in set[str]().union(*near))
        found.update(f"from start < {d}" for d in DISTANCES if i < d)
        found.update(f"to end < {d}" for d in DISTANCES if len(texts) - 1 - i < d)
        found.add(f"indent {indents[i].bit_length()}")
        found.add(f"length {len(text).bit_length()}")
        found.add(f"repeated {min(repeated[shapes[i]].bit_length(), 5)}")
        if i == 0 or not shapes[i - 1]:
            found.add("starts a paragraph")
        if i > 0 and indents[i] < indents[i - 1]:
            found.add("less indented than before")
        if i + 1 < len(texts) and indents[i] < indents[i + 1]:
            found.add("next one is indented")
        result.append(found)
    return result


@cache
def weights() -> dict[str, float]:
    loaded: dict[str, float] = json.loads(WEIGHTS.read_text(encoding="utf-8"))
    return loaded


def scores(step: Sequence[str]) -> list[float]:
    """One score per line of the step. The highest one is the best guess."""
    known = weights()
    return [sum(known.get(name, 0.0) for name in found) for found in features(step)]
