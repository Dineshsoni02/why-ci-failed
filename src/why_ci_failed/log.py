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
RED = re.compile(r"\x1b\[(?:[\d;]*;)?(?:[39]1|38;5;(?:1|9|160|196)|[41]01|41)(?:;[\d;]*)?m")
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")

# What GitHub Actions puts before the text: "gh run view --log" adds the job and the step,
# and every downloaded log has the time.
GITHUB_PREFIX = re.compile(
    r"^(?:[^\t]*\t[^\t]*\t)?\ufeff?\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z ?",
)


@dataclass(frozen=True)
class Line:
    number: int
    """Counted from 1, as in `grep -n`."""
    text: str
    """The line as a terminal shows it, without colour codes and time stamps."""
    red: bool = False


def read_log(data: bytes) -> list[Line]:
    text = decode(data)
    raw_lines = text.split("\n")
    if raw_lines[-1] == "":
        raw_lines.pop()
    return [
        Line(number, visible_text(raw), bool(RED.search(raw)))
        for number, raw in enumerate(raw_lines, start=1)
    ]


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
