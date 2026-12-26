"""Finds the output of the command that failed.

Most of a log comes from commands that worked. Travis CI and GitHub Actions both print a command
before its output, and both add a line when it failed. The reason is usually between those two.
"""

import re

from why_ci_failed.log import Line

COMMAND = re.compile(r"^(?:\$ |##\[group\]Run )")
# Travis CI tries some commands again: 'The command "npm install" failed. Retrying, 2 of 3.'
# That line isn't in the list, because the build only stops when the last try fails too.
FAILED = re.compile(
    r'" (?:exited with [1-9]\d*\.|failed and exited with [1-9].*|failed \d+ times\.)$'
    r"|^##\[error\]Process completed with exit code [1-9]"
)
GITHUB_ERROR = "##[error]"


def failed_step(lines: list[Line]) -> list[Line]:
    """The first step that failed, from its command to the line that says so.

    Without a line that marks a failure, this goes from the last command to the end of the log.
    """
    last = next((line.number for line in lines if FAILED.search(line.text)), None)
    if last is None:
        # An action that isn't a shell command fails with its own message.
        errors = [line.number for line in lines if line.text.startswith(GITHUB_ERROR)]
        last = errors[-1] if errors else last_line_with_text(lines)
    before = reversed(lines[: last - 1])
    first = next((line.number for line in before if COMMAND.search(line.text)), 1)
    return lines[first - 1 : last]


def last_line_with_text(lines: list[Line]) -> int:
    return next((line.number for line in reversed(lines) if line.text), len(lines))
