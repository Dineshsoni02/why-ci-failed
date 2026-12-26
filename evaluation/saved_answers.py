"""Asks a language model slowly, and never the same question twice."""

import hashlib
import json
import time
from collections.abc import Mapping
from pathlib import Path

from why_ci_failed.explain import Answers
from why_ci_failed.model import ModelError


class UnfinishedError(Exception):
    """The run has to stop here, but it can go on later. The message is a part of a sentence."""


class Pace:
    """Keeps to the limits of a free service. Call it before every request."""

    def __init__(self, per_minute: float, limit: int) -> None:
        self.seconds = 60 / per_minute
        self.limit = limit
        self.used = 0
        self.next = 0.0

    def __call__(self) -> None:
        if self.used >= self.limit:
            raise UnfinishedError("the limit for the number of requests is reached")
        self.used += 1
        time.sleep(max(0.0, self.next - time.monotonic()))
        self.next = time.monotonic() + self.seconds


class SavedAnswers:
    """A model that remembers its answers in a file.

    A problem with the service must not look like an answer. So it ends the run instead of letting
    the rules answer, as they do in the tool.
    """

    def __init__(self, file: Path, name: str, live: Answers | None) -> None:
        self.file = file
        self.name = name
        self.live = live
        saved = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        self.known: dict[str, str] = {
            answer["question"]: answer["text"] for answer in map(json.loads, saved)
        }

    def answer(self, instructions: str, question: str, schema: Mapping[str, object]) -> str:
        everything = json.dumps([self.name, instructions, question, schema])
        key = hashlib.sha256(everything.encode()).hexdigest()
        if key not in self.known:
            self.known[key] = self.ask(key, instructions, question, schema)
        return self.known[key]

    def ask(self, key: str, instructions: str, question: str, schema: Mapping[str, object]) -> str:
        if self.live is None:
            raise UnfinishedError("there is no saved answer, and no key to ask for one")
        start = time.monotonic()
        try:
            text = self.live.answer(instructions, question, schema)
        except ModelError as error:
            raise UnfinishedError(str(error)) from error
        seconds = round(time.monotonic() - start, 1)
        self.file.parent.mkdir(exist_ok=True)
        with self.file.open("a", encoding="utf-8", newline="\n") as file:
            answer = {"question": key, "seconds": seconds, "text": text}
            file.write(json.dumps(answer, ensure_ascii=False) + "\n")
        return text
