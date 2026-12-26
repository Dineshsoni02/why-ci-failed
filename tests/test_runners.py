import pytest

from why_ci_failed.runners import FAILED_TEST, STARTS_REPORT, first_failed_test

EXAMPLES = {
    "pytest": "_________________ TestCart.test_total[eur] _________________",
    "unittest (Python)": "FAIL: test_total (tests.test_cart.CartTest)",
    "Surefire (Maven)": "total(shop.CartTest)  Time elapsed: 0.02 sec  <<< FAILURE!",
    "Gradle": "shop.CartTest > adds up prices FAILED",
    "ScalaTest": "[info] - should add up prices *** FAILED ***",
    "go test": "    --- FAIL: TestTotal/eur (0.00s)",
    "cargo test": "---- cart::tests::total stdout ----",
    "cargo nextest": "        FAIL [   0.012s] shop cart::tests::total",
    "TAP, Test::More (Perl)": "not ok 3 - adds up prices",
    "PHPUnit": "There were 2 failures:",
    "run-tests (PHP)": "FAIL Sorting an empty array [ext/standard/tests/array/sort.phpt] ",
    "RSpec, Hspec": "Failures:",
    "Mocha": "  2 failing",
    "Jest": "  ● Cart › adds up prices",
    "Vitest": " FAIL  src/cart.test.ts > Cart > adds up prices",
    "Playwright": "  1) [chromium] › cart.spec.ts:3:5 › adds up prices ────────",
    "node --test": "✖ failing tests:",
    "Karma": "Firefox 60.0.0 (Windows 7.0.0) Cart adds up prices FAILED",
    "Minitest": "  1) Failure:",
    "ExUnit": "  1) test adds up prices (Shop.CartTest)",
    "GoogleTest, Catch2": "test/cart_test.cc:12: Failure",
    "XCTest": "/src/CartTests.swift:9: error: -[Shop.CartTests testTotal] : XCTAssertEqual failed",
    "Common Test, EUnit": "cart_SUITE:total failed on line 195",
    "Tasty": "    adds up prices:  FAIL (0.03s)",
    "Pester": "  [-] adds up prices 12ms",
    "xUnit.net": "    Shop.Tests.CartFixture.Should_add_up_prices [FAIL]",
    "NUnit": "1) Failed : Shop.Tests.CartFixture.Total",
    "dotnet test": "  Failed Shop.Tests.CartFixture.Total [12 ms]",
    "Dart, Flutter": "00:02 +4 -1: adds up prices [E]",
    "testthat (R)": "── Failure (test-cart.R:5:3): adds up prices ──────",
    "Test (Julia)": "cart: Test Failed at /home/runner/work/test/runtests.jl:4",
}


def test_every_runner_has_an_example() -> None:
    assert EXAMPLES.keys() == FAILED_TEST.keys()


@pytest.mark.parametrize("line", EXAMPLES.values(), ids=EXAMPLES.keys())
def test_start_of_a_report_is_recognized(line: str) -> None:
    assert STARTS_REPORT.fullmatch(line)


@pytest.mark.parametrize(
    "line",
    [
        "",
        "12 passing (3s)",
        "ok 3 - adds up prices",
        "test cart::tests::total ... FAILED",
        "XFAIL Known bug [ext/standard/tests/array/sort.phpt]",
        "Tests run: 12, Failures: 0, Errors: 0, Skipped: 0",
        "error: cannot find module 'left-pad'",
        "Failed to fetch http://example.org/packages 404 Not Found",
    ],
)
def test_other_lines_are_not(line: str) -> None:
    assert not STARTS_REPORT.fullmatch(line)


def test_first_report_of_the_step_is_taken() -> None:
    assert first_failed_test(["$ pytest", "...F.F", "___ test_a ___", "___ test_b ___"]) == 2
    assert first_failed_test(["$ make", "error: missing ;"]) is None
