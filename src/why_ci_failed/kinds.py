"""The kinds of failure, and rules that guess the kind when no language model is asked."""

import re
from collections.abc import Iterable, Mapping
from typing import Literal

from why_ci_failed.reports import LONGEST, STARTS_TEST_REPORT

Kind = Literal["test", "build", "dependency", "style check", "network", "time limit", "other"]

STYLE_TOOL = (
    "(?:eslint|prettier|stylelint|rubocop|flake8|pylint|ruff|gofmt|rustfmt|clippy|checkstyle"
    "|ktlint|phpstan|psalm|pre-commit)"
)
# The special kinds come before the general ones, because many messages of the special kinds
# contain words such as "error" and "failed" as well.
IN_THE_LOG: Mapping[Kind, str] = {
    "time limit": r"no output has been received in the last|maximum (?:execution )?time"
    r"|\btime(?:d )?-?out\b",
    "network": r"could ?n[o']t resolve host|name resolution|unable to connect|failed to connect"
    r"|connection (?:refused|reset)|network is unreachable|tls handshake|ssl connect error"
    r"|failed to open tcp|\bE(?:TIMEDOUT|CONNRESET|CONNREFUSED|NOTFOUND|AI_AGAIN)\b"
    r"|returned error: \d{3}|bad gateway|service (?:temporarily )?unavailable|\b404 not found",
    "dependency": r"no matching (?:distribution|package|version)"
    r"|could not find (?:a version|gem)|unable to (?:locate package|find image)"
    r"|(?:resolve|unmet|missing)(?: peer)? dependenc|compatible versions|can't find crate"
    r"|packages? .*not (?:available|found|installed)|cannot find (?:module|package)"
    r"|no module named|error while loading shared libraries",
    "style check": rf"\b(?:{STYLE_TOOL}|lint(?:er|ing)?)\b"
    r"|line (?:too long|longer)|modified by this hook|trailing (?:white)?space",
    "test": r"assert|\bfailed tests?\b|\btests? failed"
    r"|\b[1-9]\d* (?:tests? )?fail(?:ed|ures?|ing)",
    "build": r"\berror\b|\w+Error\b|undefined|unresolved|undeclared|syntax|compil|\bmake: \*\*\*"
    r"|no such file|no rakefile|command not found|warning:",
}
IN_THE_COMMAND: Mapping[Kind, str] = {
    "style check": rf"{STYLE_TOOL}|lint|fmt|(?<!-)\bformat\b|code.?style",
    "test": r"test|check|spec",
    "dependency": r"install",
    "build": r"build|make|compile",
}


def guess_kind(command: str, explanation: Iterable[str]) -> Kind:
    """Goes by the first line of the explanation that says something, or else by the command."""
    by_command = first_match(IN_THE_COMMAND, command)
    for line in explanation:
        text = line[:LONGEST]
        if STARTS_TEST_REPORT.fullmatch(text):
            return "test"
        if kind := first_match(IN_THE_LOG, text):
            # "error" can be anything, so the name of a linter says more.
            return "style check" if kind == "build" and by_command == "style check" else kind
    return by_command or "other"


def first_match(rules: Mapping[Kind, str], text: str) -> Kind | None:
    return next((kind for kind, rule in rules.items() if re.search(rule, text, re.I)), None)
