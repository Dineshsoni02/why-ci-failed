"""Finds the output of the command that failed.

Most of a log comes from commands that worked. Travis CI and GitHub Actions both print a command
before its output, and both add a line when it failed. The reason is usually between those two.
"""

import re
from dataclasses import dataclass

from why_ci_failed.log import Line

# Travis CI tries some commands again: 'The command "npm install" failed. Retrying, 2 of 3.'
# That line isn't in the list, because the build only stops when the last try fails too.
FAILED = re.compile(
    r'" (?:exited with [1-9]\d*\.|failed and exited with [1-9].*|failed \d+ times\.)$'
    r"|^##\[error\]Process completed with exit code [1-9]"
)
TRAVIS_COMMAND = "$ "
GITHUB_COMMAND = "##[group]Run "
GITHUB_END_OF_GROUP = "##[endgroup]"
GITHUB_SETTINGS = ("shell: ", "with:", "env:")
GITHUB_ERROR = "##[error]"


@dataclass(frozen=True)
class Step:
    command: str
    """Empty if the log doesn't say."""
    lines: list[Line]


def failed_step(lines: list[Line]) -> Step:
    """The first step that failed, up to the line that says so.

    Without a line that marks a failure, this goes from the last command to the end of the log.
    """
    last = next((line.number for line in lines if FAILED.search(line.text)), None)
    if last is None:
        # An action that isn't a shell command fails with its own message.
        errors = [line.number for line in lines if line.text.startswith(GITHUB_ERROR)]
        last = errors[-1] if errors else last_line_with_text(lines)

    for i in reversed(range(last - 1)):
        text = lines[i].text
        if text.startswith(TRAVIS_COMMAND):
            return Step(text.removeprefix(TRAVIS_COMMAND), lines[i:last])
        if text.startswith(GITHUB_COMMAND):
            settings = github_settings(lines[i + 1 : last])
            if settings is not None:
                output = lines[i + 1 + settings + 1 : last]
                return Step(text.removeprefix(GITHUB_COMMAND), output)
    return Step("", lines[:last])


def github_settings(after_command: list[Line]) -> int | None:
    """How many lines with settings follow the command, before its output starts.

    None if this is no command, but a group that a script itself has named "Run ...".
    """
    texts = [line.text for line in after_command]
    if GITHUB_END_OF_GROUP not in texts:
        return None
    end = texts.index(GITHUB_END_OF_GROUP)
    if end and not any(text.startswith(GITHUB_SETTINGS) for text in texts[:end]):
        return None
    return end


def last_line_with_text(lines: list[Line]) -> int:
    return next((line.number for line in reversed(lines) if line.text), len(lines))
