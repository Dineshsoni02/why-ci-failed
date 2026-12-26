"""Recognizes the first line of a report about a failure, in the formats of well-known tools.

Where a test runner prints a failure twice, the pattern is for the place with the details, not for
the summary. tests/test_reports.py has an example line for each of them.
"""

import re
from collections.abc import Iterable, Sequence

FAILED_TEST = {
    "pytest": r"_+ \S.* _+|=+ (?:FAILURES|ERRORS) =+",
    "unittest (Python)": r"(?:FAIL|ERROR): \w+ \(.*",
    "Surefire (Maven)": r".*<<< (?:FAILURE|ERROR)!.*",
    "Gradle": r"\S.* > .+ FAILED",
    "ScalaTest": r".*\*\*\* FAILED \*\*\*.*",
    "go test": r"\s*--- FAIL: .+",
    "cargo test": r"---- .+ stdout ----|thread '.+' .*panicked at .*",
    "cargo nextest": r"\s*FAIL \[\s*[\d.]+s\] .+",
    "TAP, Test::More (Perl)": r"not ok\b.*|#\s+Failed test\b.*",
    "PHPUnit": r"There (?:was|were) \d+ (?:failure|error)s?:",
    "run-tests (PHP)": r"FAIL .+\.phpt\].*",
    "RSpec, Hspec": r"Failures:|An error occurred while loading \S+",
    "Mocha": r"\s*\d+ failing",
    "Jest": r"\s*● (?:.+ › .+|Test suite failed to run)",
    "Vitest": r"\s*FAIL\s+\S+ > .+",
    "Playwright": r"\s*1\) .+ › .+",
    "node --test": r"✖ failing tests:",
    "Karma": r"\S+ [\d.]+ \([^)]+\) .+ FAILED",
    "Minitest": r"\s*(?:\d+\) )?(?:Failure|Error):",
    "ExUnit": r"\s*1\) (?:test|doctest|property) .+",
    "GoogleTest, Catch2": r"\S+:\d+: (?:Failure|FAILED:)",
    "XCTest": r".+: error: (?:-\[.+\]|\w+\.\w+) : .+",
    "Common Test, EUnit": r".* failed on line \d+|.*\*failed\*",
    "Tasty": r".+:\s+FAIL(?: \([\d.]+s\))?",
    "Pester": r"\s*\[-\] .+",
    "xUnit.net": r"(?:\[xUnit\.net [\d:.]+\])?\s+\S.* \[FAIL\]",
    "NUnit": r"\d+\) (?:Failed|Error) : .+",
    "dotnet test": r"\s*(?:X|Failed) \S.* \[[<\d].*\]",
    "Dart, Flutter": r"\d+:\d+ .*-\d+: .+ \[E\]",
    "testthat (R)": r"[─-]+ (?:\d+\. )?(?:Failure|Error)\b.*",
    "Test (Julia)": r".*: Test Failed at .+|.*Error During Test at .+",
}
OTHER_REPORTS = {
    # Many tools print this for GitHub, which then shows it next to the changed code. Some only say
    # that a program exited with an error, which explains nothing.
    "GitHub Actions": r"##\[error\](?!.*\bexit(?:ed)?\b).+",
    "pre-commit": r"\S.*\.{3,}Failed",
}


def any_of(patterns: Iterable[str]) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{pattern})" for pattern in patterns))


LONGEST = 1000
"""Only this many characters of a line are looked at, because a minified script can be one line."""
STARTS_TEST_REPORT = any_of(FAILED_TEST.values())
STARTS_REPORT = any_of([*FAILED_TEST.values(), *OTHER_REPORTS.values()])


def first_report(step: Sequence[str]) -> int | None:
    """The position of the first line that starts a report, among the lines of a step.

    The last line doesn't count. It says that the step has failed, but rarely why.
    """
    starts = (STARTS_REPORT.fullmatch(text[:LONGEST]) for text in step[:-1])
    return next((i for i, start in enumerate(starts) if start), None)
