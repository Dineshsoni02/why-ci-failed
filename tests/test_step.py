from why_ci_failed.log import Line
from why_ci_failed.step import Step, failed_step


def lines(text: str) -> list[Line]:
    return [Line(number, line) for number, line in enumerate(text.splitlines(), start=1)]


def summary(step: Step) -> tuple[str, int, int]:
    return step.command, step.lines[0].number, step.lines[-1].number


def test_travis_step_goes_from_the_command_to_its_exit_code() -> None:
    log = lines(
        """\
$ npm install
error: a harmless one
The command "npm install" exited with 0.
$ npm test
1 failing
The command "npm test" exited with 1.
$ cat debug.log
Done. Your build exited with 1."""
    )
    assert summary(failed_step(log)) == ("npm test", 4, 6)


def test_the_first_failure_counts() -> None:
    log = lines(
        """\
$ make lint
The command "make lint" exited with 2.
$ make test
The command "make test" exited with 1."""
    )
    assert summary(failed_step(log)) == ("make lint", 1, 2)


def test_a_command_that_worked_when_tried_again_did_not_fail() -> None:
    log = lines(
        """\
$ npm install
npm ERR! network
The command "eval npm install " failed. Retrying, 2 of 3.
added 3 packages
$ npm test
The command "npm test" exited with 1."""
    )
    assert summary(failed_step(log)) == ("npm test", 5, 6)


def test_a_command_that_failed_every_time_did() -> None:
    log = lines(
        """\
$ git clone x
The command "eval git clone x" failed. Retrying, 2 of 3.
The command "eval git clone x" failed 3 times.
The command "git checkout" failed and exited with 128 during ."""
    )
    assert summary(failed_step(log)) == ("git clone x", 1, 3)


def test_command_over_several_lines() -> None:
    log = lines('$ make a &&\n  make b\nboom\nThe command "make a &&\n  make b" exited with 1.')
    assert summary(failed_step(log)) == ("make a &&", 1, 5)


GITHUB_RUN = """\
##[group]Run actions/checkout@v4
with:
  fetch-depth: 1
##[endgroup]
Syncing repository
##[group]Run pytest
pytest
shell: /usr/bin/bash -e {0}
env:
  CI: error
##[endgroup]
1 failed
"""


def test_github_step_starts_after_its_settings() -> None:
    log = lines(GITHUB_RUN + "##[error]Process completed with exit code 1.\nPost job cleanup.")
    assert summary(failed_step(log)) == ("pytest", 12, 13)


def test_github_group_that_a_script_named_run_is_output() -> None:
    log = lines(
        GITHUB_RUN
        + """\
##[group]Run integration tests
boom
##[endgroup]
##[error]Process completed with exit code 1."""
    )
    assert summary(failed_step(log)) == ("pytest", 12, 16)


def test_github_action_fails_with_its_own_message() -> None:
    log = lines(
        """\
##[group]Run astral-sh/setup-uv@v6
##[endgroup]
##[error]The operation was aborted due to timeout
Post job cleanup."""
    )
    assert summary(failed_step(log)) == ("astral-sh/setup-uv@v6", 3, 3)


def test_unknown_format_is_looked_at_completely() -> None:
    assert summary(failed_step(lines("compiling\nerror: missing ;\n\n"))) == ("", 1, 2)
