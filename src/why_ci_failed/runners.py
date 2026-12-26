"""Recognizes how well-known test runners start the report of a failed test.

Where a runner prints a failure twice, the pattern is for the place with the details, not for the
summary. tests/test_runners.py has an example line for each of them.
"""

import re
from collections.abc import Sequence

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
STARTS_REPORT = re.compile("|".join(f"(?:{pattern})" for pattern in FAILED_TEST.values()))


def first_failed_test(step: Sequence[str]) -> int | None:
    """The position of the first line that starts a report, among the lines of a step."""
    return next((i for i, text in enumerate(step) if STARTS_REPORT.fullmatch(text)), None)
