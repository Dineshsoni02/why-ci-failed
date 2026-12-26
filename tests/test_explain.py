import json
import time

import pytest

from tests.stand_in import Reply, StandIn
from why_ci_failed.explain import explain
from why_ci_failed.locate import LIMIT
from why_ci_failed.log import Line
from why_ci_failed.model import Model

TESTS = """\
$ npm test
> shop@1.2.0 test
> mocha
  ✓ loads the shop
  1 failing
  1) Cart adds up prices:
     AssertionError: expected 12 to equal 10
      at Context.<anonymous> (test/cart.js:7:5)
npm ERR! Test failed.
The command "npm test" exited with 1.
$ cat npm-debug.log
Done. Your build exited with 1."""


def lines(text: str) -> list[Line]:
    return [Line(number, line) for number, line in enumerate(text.splitlines(), start=1)]


def reply(first: int, last: int, sentence: str = "A price is wrong.", sure: bool = True) -> Reply:
    answer = {"first_line": first, "last_line": last, "sentence": sentence}
    return Reply(json.dumps(answer | {"kind": "test", "sure": sure}))


def model(service: StandIn) -> Model:
    return Model(service.settings, waits=())


def test_without_a_model() -> None:
    result = explain(lines(TESTS), None)
    assert result.command == "npm test"
    assert result.lines == lines(TESTS)[:10]
    assert (result.first, result.last) == (5, 5)
    assert result.sentence == (
        "The log says: 1) Cart adds up prices: AssertionError: expected 12 to equal 10"
    )
    assert result.kind == "test"
    assert result.sure
    assert not result.by_model
    assert "without a language model, because none is set up." in result.how


def test_model_chooses_and_the_lines_come_from_the_log(service: StandIn) -> None:
    service.replies = [reply(6, 8, "`Cart adds up prices` got 12 instead of 10.")]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (6, 8)
    assert result.lines == lines(TESTS)[:10]
    assert result.sentence == "`Cart adds up prices` got 12 instead of 10."
    assert result.sure
    assert result.by_model
    assert result.how == "The language model stand-in-model chose these lines."


def test_model_never_sees_a_secret_but_the_user_sees_the_real_line(service: StandIn) -> None:
    service.replies = [reply(6, 8)]
    result = explain(lines(TESTS.replace("> mocha", "NPM_TOKEN=abcdef123")), model(service))
    assert "abcdef123" not in json.dumps(service.requests)
    assert result.how.endswith("Texts that look like secrets were taken out before: 1.")
    assert Line(3, "NPM_TOKEN=abcdef123") in result.lines


def test_rules_answer_when_the_model_makes_up_a_line(service: StandIn) -> None:
    service.replies = [reply(6, 99)]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (5, 5)
    assert not result.by_model
    assert "because the model chose line 99, which it had never seen." in result.how


def test_rules_answer_when_the_service_is_down(service: StandIn) -> None:
    service.replies = [Reply(status=503)]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (5, 5)
    assert not result.by_model
    assert "because the model service answered with HTTP 503." in result.how


def test_sentence_with_a_made_up_name_is_replaced(service: StandIn) -> None:
    service.replies = [reply(6, 8, "`Basket` is broken.")]
    result = explain(lines(TESTS), model(service))
    assert result.sentence.startswith("The log says: 1) Cart adds up prices:")
    assert result.how.endswith("Its sentence was left out, because the log has no “Basket”.")
    assert (result.first, result.last) == (6, 8)


LONG = "\n".join(
    [
        "$ make",
        *(f"Compiling module{i}.c" for i in range(300)),
        "src/cart.c:12:5: error: expected ';' before 'return'",
        *(f"Linking part{i}" for i in range(300)),
        'The command "make" exited with 2.',
    ]
)


def test_not_sure_when_model_and_rules_disagree(service: StandIn) -> None:
    service.replies = [reply(600, 600)]
    result = explain(lines(LONG), model(service))
    assert result.first == 600
    assert not result.sure
    assert result.elsewhere[0].text == "src/cart.c:12:5: error: expected ';' before 'return'"


def test_not_sure_when_the_model_is_not(service: StandIn) -> None:
    service.replies = [reply(302, 302, sure=False)]
    result = explain(lines(LONG), model(service))
    assert result.first == 302
    assert not result.sure


def test_shows_some_lines_around_the_choice_of_the_model(service: StandIn) -> None:
    service.replies = [reply(302, 303)]
    result = explain(lines(LONG), model(service))
    assert (result.first, result.last) == (302, 303)
    assert [line.number for line in result.lines] == list(range(297, 309))


def test_never_shows_more_than_a_screen(service: StandIn) -> None:
    service.replies = [reply(565, 602)]
    result = explain(lines(LONG), model(service))
    assert [line.number for line in result.lines] == list(range(560, 560 + LIMIT))
    assert result.last == 560 + LIMIT - 1


def test_endless_line_does_not_end_up_in_the_sentence() -> None:
    result = explain(lines("$ make\nerror: " + "x" * 5000 + "\nThe build exited with 1."), None)
    assert len(result.sentence) < 400
    assert result.sentence.endswith("more characters)")


@pytest.mark.parametrize("part", ["x > ", "="])
def test_very_long_lines_take_no_time(part: str) -> None:
    log = lines(TESTS)
    for i in (3, 5):  # before the report about the failed test, and in it
        log[i] = Line(i + 1, part * (100_000 // len(part)) + "x")
    started = time.perf_counter()
    explain(log, None)
    assert time.perf_counter() - started < 2
