import json

from tests.stand_in import Reply, StandIn
from why_ci_failed.explain import explain
from why_ci_failed.locate import LIMIT
from why_ci_failed.log import Line
from why_ci_failed.model import Model

TESTS = """\
$ npm test
> mocha
export NPM_TOKEN=abcdef123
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
    assert (result.first, result.last) == (5, 10)
    assert result.sentence == "The log says: 1) Cart adds up prices:"
    assert result.kind == "test"
    assert result.sure
    assert result.model is None
    assert result.note == "No language model is set up."


def test_model_chooses_and_the_lines_come_from_the_log(service: StandIn) -> None:
    service.replies = [reply(6, 8, "`Cart adds up prices` got 12 instead of 10.")]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (6, 8)
    assert result.lines == lines(TESTS)[2:10]
    assert result.sentence == "`Cart adds up prices` got 12 instead of 10."
    assert result.sure
    assert result.model == "stand-in-model"
    assert result.note == ""


def test_model_never_sees_a_secret_but_the_user_sees_the_real_line(service: StandIn) -> None:
    service.replies = [reply(6, 8)]
    result = explain(lines(TESTS), model(service))
    assert "abcdef123" not in json.dumps(service.requests)
    assert result.removed_secrets == 1
    assert Line(3, "export NPM_TOKEN=abcdef123") in result.lines


def test_rules_answer_when_the_model_makes_up_a_line(service: StandIn) -> None:
    service.replies = [reply(6, 99)]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (5, 10)
    assert result.model is None
    assert result.note == "The model chose line 99, which it had never seen."


def test_rules_answer_when_the_service_is_down(service: StandIn) -> None:
    service.replies = [Reply(status=503)]
    result = explain(lines(TESTS), model(service))
    assert (result.first, result.last) == (5, 10)
    assert result.model is None
    assert result.note == "The model service answered with HTTP 503."


def test_sentence_with_a_made_up_name_is_replaced(service: StandIn) -> None:
    service.replies = [reply(6, 8, "`Basket` is broken.")]
    result = explain(lines(TESTS), model(service))
    assert result.sentence == "The log says: 1) Cart adds up prices:"
    assert "“Basket”" in result.note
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


def test_never_shows_more_than_a_screen(service: StandIn) -> None:
    service.replies = [reply(565, 602)]
    result = explain(lines(LONG), model(service))
    assert [line.number for line in result.lines] == list(range(562, 562 + LIMIT))
    assert result.last == 562 + LIMIT - 1
