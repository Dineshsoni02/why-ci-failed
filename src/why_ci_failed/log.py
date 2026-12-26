"""Turns the bytes of a build log into numbered lines of plain text."""

import re
from dataclasses import dataclass

ESCAPE = re.compile(
    r"""\x1b(?:
        \[ [0-?]* [ -/]* [@-~]            # colours, cursor movements, erasing
      | \] [^\x07\x1b]* (?:\x07|\x1b\\)?  # window titles and links
      | [ -/]* [0-~]                      # everything else, such as the choice of a character set
    )""",
    re.VERBOSE,
)
ERASES_LINE = re.compile(r"\x1b\[[012]?K")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")

# What GitHub Actions puts before the text: "gh run view --log" adds the job and the step,
# and every downloaded log has the time.
GITHUB_PREFIX = re.compile(
    r"^(?:[^\t]*\t[^\t]*\t)?\ufeff?\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z ?",
)


GITHUB_MARK = re.compile(r"^##\[\w+\]")


@dataclass(frozen=True)
class Line:
    number: int
    """Counted from 1, as in `grep -n`."""
    text: str
    """The line as a terminal shows it, without colours and without GitHub's time stamp."""

    @property
    def message(self) -> str:
        """The text without a mark such as ##[error], which GitHub puts before some lines."""
        return GITHUB_MARK.sub("", self.text)


class NotALogError(Exception):
    """The message is for the user."""


def read_log(data: bytes) -> list[Line]:
    if data.startswith(b"PK\x03\x04"):
        raise NotALogError("This is a ZIP archive. Please unpack it and choose one log from it.")
    text = decode(data)
    if "\0" in text:
        raise NotALogError("This isn't a text file.")
    raw_lines = text.split("\n")
    if raw_lines[-1] == "":
        raw_lines.pop()
    lines = [Line(number, visible_text(raw)) for number, raw in enumerate(raw_lines, start=1)]
    if not any(line.text for line in lines):
        raise NotALogError("This log is empty.")
    return lines


def decode(data: bytes) -> str:
    # Older PowerShell versions write UTF-16 when the output of a command goes to a file.
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8-sig", "replace")


def visible_text(raw: str) -> str:
    """What a terminal shows after it has printed the whole line.

    A carriage return goes back to the start of the line, so progress bars overwrite themselves.
    """
    raw = GITHUB_PREFIX.sub("", raw)
    shown = ""
    for part in raw.split("\r"):
        if ERASES_LINE.search(part):
            shown = ""
        text = ESCAPE.sub("", part)
        if "\b" in text:
            text = apply_backspaces(text)
        text = CONTROL.sub("", text).rstrip()
        if text:
            shown = text
    return shown


def apply_backspaces(text: str) -> str:
    shown: list[str] = []
    for character in text:
        if character != "\b":
            shown.append(character)
        elif shown:
            shown.pop()
    return "".join(shown)


def shorten(text: str, length: int) -> str:
    left_out = len(text) - length
    return f"{text[:length]} … ({left_out:,} more characters)" if left_out > 0 else text
