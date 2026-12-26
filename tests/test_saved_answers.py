import time
from pathlib import Path

import pytest

from evaluation.saved_answers import Pace, SavedAnswers, UnfinishedError
from tests.stand_in import Reply, StandIn
from why_ci_failed.model import Model

SCHEMA = {"type": "object"}


def test_the_same_question_is_asked_once(service: StandIn, tmp_path: Path) -> None:
    file = tmp_path / "answers" / "tuning.jsonl"
    service.replies = [Reply("“first”"), Reply("second"), Reply("third")]
    for _ in range(2):
        model = SavedAnswers(file, "stand-in-model", Model(service.settings))
        assert model.answer("Be brief.", "Why?", SCHEMA) == "“first”"
        assert model.answer("Be brief.", "Why not?", SCHEMA) == "second"
    assert len(service.requests) == 2

    without_key = SavedAnswers(file, "stand-in-model", None)
    assert without_key.answer("Be brief.", "Why?", SCHEMA) == "“first”"


@pytest.mark.parametrize(
    ("name", "instructions", "schema"),
    [
        ("another-model", "Be brief.", SCHEMA),
        ("stand-in-model", "Take your time.", SCHEMA),
        ("stand-in-model", "Be brief.", {"type": "string"}),
    ],
)
def test_another_model_or_instruction_is_another_question(
    service: StandIn, tmp_path: Path, name: str, instructions: str, schema: dict[str, object]
) -> None:
    service.replies = [Reply("first")]
    file = tmp_path / "answers.jsonl"
    SavedAnswers(file, "stand-in-model", Model(service.settings)).answer("Be brief.", "", SCHEMA)
    with pytest.raises(UnfinishedError, match="no saved answer"):
        SavedAnswers(file, name, None).answer(instructions, "", schema)


def test_problem_with_the_service_ends_the_run_and_is_not_saved(
    service: StandIn, tmp_path: Path
) -> None:
    service.replies = [Reply(status=503), Reply("fine")]
    model = SavedAnswers(tmp_path / "answers.jsonl", "", Model(service.settings, waits=()))
    with pytest.raises(UnfinishedError, match="HTTP 503"):
        model.answer("", "", SCHEMA)
    assert model.answer("", "", SCHEMA) == "fine"


def test_every_try_counts_for_the_limit(service: StandIn) -> None:
    service.replies = [Reply(status=503), Reply(status=503), Reply("too late")]
    model = Model(service.settings, waits=(0, 0), before_request=Pace(6000, limit=2))
    with pytest.raises(UnfinishedError, match="limit for the number of requests"):
        model.answer("", "", SCHEMA)
    assert len(service.requests) == 2


def test_requests_are_spread_over_the_minute() -> None:
    pace = Pace(per_minute=600, limit=3)
    start = time.monotonic()
    for _ in range(3):
        pace()
    assert time.monotonic() - start >= 0.19
