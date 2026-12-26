import pytest

from tests.stand_in import Reply, StandIn
from why_ci_failed.model import (
    GEMINI,
    DailyLimitError,
    Model,
    ModelError,
    Settings,
    settings_from_environment,
)

SCHEMA = {"type": "object"}


def ask(service: StandIn, waits: tuple[float, ...] = (0,), time_limit: float = 5) -> str:
    return Model(service.settings, time_limit, waits).answer("Be brief.", "Why?", SCHEMA)


def test_sends_the_question_and_returns_the_text(service: StandIn) -> None:
    service.replies = [Reply('{"first_line": 1}')]
    assert ask(service) == '{"first_line": 1}'
    assert service.keys == ["Bearer key-of-the-test"]
    assert service.requests == [
        {
            "model": "stand-in-model",
            "messages": [
                {"role": "system", "content": "Be brief."},
                {"role": "user", "content": "Why?"},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": SCHEMA},
            },
        }
    ]


@pytest.mark.parametrize("status", [429, 500, 503])
def test_tries_again_when_the_service_is_busy(service: StandIn, status: int) -> None:
    service.replies = [Reply(status=status), Reply("fine")]
    assert ask(service) == "fine"


def test_gives_up_after_the_last_try(service: StandIn) -> None:
    service.replies = [Reply(status=503), Reply(status=503), Reply("too late")]
    with pytest.raises(ModelError, match="answered with HTTP 503"):
        ask(service)
    assert len(service.requests) == 2


def test_tries_again_when_there_is_no_answer(service: StandIn) -> None:
    service.replies = [Reply("late", delay=0.5), Reply("fine")]
    assert ask(service, time_limit=0.2) == "fine"


def test_does_not_try_again_when_the_daily_limit_is_used_up(service: StandIn) -> None:
    quota = '{"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}]}}'
    service.replies = [Reply(status=429, body=quota), Reply("fine")]
    with pytest.raises(DailyLimitError):
        ask(service)
    assert len(service.requests) == 1


def test_does_not_try_again_when_the_request_is_refused(service: StandIn) -> None:
    service.replies = [Reply(status=401, body="bad key: key-of-the-test"), Reply("fine")]
    with pytest.raises(ModelError, match="refused the request with HTTP 401") as error:
        ask(service)
    assert "key-of-the-test" not in str(error.value)
    assert len(service.requests) == 1


@pytest.mark.parametrize("body", ["", "<html>", "[]", '{"choices": []}', '{"choices": [{}]}'])
def test_unknown_format_is_an_error(service: StandIn, body: str) -> None:
    service.replies = [Reply(body=body)]
    with pytest.raises(ModelError, match="unknown format"):
        ask(service)


def test_unreachable_service_is_an_error() -> None:
    nobody = Settings("key", "http://127.0.0.1:9", "model")
    with pytest.raises(ModelError, match="couldn't be reached"):
        Model(nobody, waits=()).answer("", "", SCHEMA)


def test_every_request_is_announced(service: StandIn) -> None:
    announced: list[int] = []
    service.replies = [Reply(status=503), Reply("fine")]
    model = Model(
        service.settings, waits=(0,), before_request=lambda: announced.append(len(service.requests))
    )
    model.answer("", "", SCHEMA)
    assert announced == [0, 1]


def test_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert settings_from_environment() is None
    monkeypatch.setenv("GEMINI_API_KEY", "abc")
    monkeypatch.setenv("WHY_CI_FAILED_BASE_URL", "")
    monkeypatch.setenv("WHY_CI_FAILED_MODEL", "another-model")
    settings = settings_from_environment()
    assert settings == Settings("abc", GEMINI, "another-model")
    assert "abc" not in repr(settings)
