import io
import json
from pathlib import Path

import pytest

from tests.stand_in import Reply, StandIn
from why_ci_failed import cli, report
from why_ci_failed.github import Job, JobLog

LOG = """\
$ npm install
added 3 packages
The command "npm install" exited with 0.
$ npm test
  1 failing
  1) Cart adds up prices:
     AssertionError: expected 12 to equal 10
The command "npm test" exited with 1.
"""


@pytest.fixture(autouse=True)
def no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def run(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> None:
    monkeypatch.setattr("sys.argv", ["why-ci-failed", *arguments])
    cli.main()


@pytest.fixture
def log(tmp_path: Path) -> Path:
    file = tmp_path / "build.log"
    file.write_text(LOG, encoding="utf-8")
    return file


def test_explains_a_file(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], log: Path
) -> None:
    run(monkeypatch, str(log))
    assert capsys.readouterr().out == (
        "The log says: 1) Cart adds up prices: AssertionError: expected 12 to equal 10\n"
        "\n"
        "Kind of failure:  test\n"
        "Confidence:       sure\n"
        "Failed step:      npm test\n"
        "\n"
        "  4  $ npm test\n"
        "> 5    1 failing\n"
        "  6    1) Cart adds up prices:\n"
        "  7       AssertionError: expected 12 to equal 10\n"
        '  8  The command "npm test" exited with 1.\n'
        "\n"
        f"{log} has 8 lines. "
        "These lines were found without a language model, because none is set up. "
        "The explanation seems to start at the marked line.\n"
    )


def test_asks_the_model_if_there_is_a_key(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    service: StandIn,
    log: Path,
) -> None:
    answer = {"first_line": 6, "last_line": 7, "sentence": "A price is wrong.", "kind": "test"}
    service.replies = [Reply(json.dumps(answer | {"sure": True}))]
    monkeypatch.setenv("GEMINI_API_KEY", service.settings.key)
    monkeypatch.setenv("WHY_CI_FAILED_BASE_URL", service.settings.base_url)
    monkeypatch.setenv("WHY_CI_FAILED_MODEL", "stand-in-model")
    run(monkeypatch, str(log))
    output = capsys.readouterr().out
    assert output.startswith("A price is wrong.\n")
    assert "> 6    1) Cart adds up prices:\n> 7       AssertionError" in output
    assert "The language model stand-in-model chose these lines." in output

    run(monkeypatch, str(log), "--no-model")
    assert "without a language model" in capsys.readouterr().out
    assert len(service.requests) == 1


def test_reads_the_standard_input(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(LOG.encode())))
    run(monkeypatch, "-")
    assert "The log has 8 lines." in capsys.readouterr().out


def test_explains_a_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    jobs = [Job("tests", "https://example.org/1"), Job("lint", "https://example.org/2")]
    monkeypatch.setattr(report, "download", lambda _: JobLog(jobs[0], LOG.encode(), jobs[1:]))
    run(monkeypatch, "https://github.com/shop/cart/actions/runs/7")
    output = capsys.readouterr().out
    assert "Failed job:       tests, https://example.org/1" in output
    assert output.endswith(
        "Other jobs of this run failed as well:\n  lint, https://example.org/2\n"
    )


@pytest.mark.parametrize("log", ["missing.log", "https://github.com/shop/cart"])
def test_problems_end_with_a_message(monkeypatch: pytest.MonkeyPatch, log: str) -> None:
    with pytest.raises(SystemExit, match=r"^why-ci-failed: "):
        run(monkeypatch, log)
