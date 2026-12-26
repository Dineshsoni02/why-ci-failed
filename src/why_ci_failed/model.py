"""A small client for chat services that understand the format of OpenAI's API."""

import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import httpx2

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_MODEL = "gemini-3.1-flash-lite"
TRY_AGAIN = {408, 429, 500, 502, 503, 504}


class ModelError(Exception):
    """The message is for the user, as a part of a sentence. It never contains the key."""


class DailyLimitError(ModelError):
    """Trying again only helps tomorrow."""


@dataclass(frozen=True)
class Settings:
    key: str = field(repr=False)
    base_url: str
    name: str


def settings_from_environment() -> Settings | None:
    """None if there is no key, because the tool then works without a language model."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    return Settings(
        key,
        os.environ.get("WHY_CI_FAILED_BASE_URL") or GEMINI,
        os.environ.get("WHY_CI_FAILED_MODEL") or GEMINI_MODEL,
    )


@dataclass(frozen=True)
class Model:
    settings: Settings
    time_limit: float = 60
    """Seconds without an answer until a request counts as failed."""
    waits: Sequence[float] = (2,)
    """Seconds before the second try, the third try and so on."""
    before_request: Callable[[], None] = lambda: None

    @property
    def name(self) -> str:
        return self.settings.name

    def answer(self, instructions: str, question: str, schema: Mapping[str, object]) -> str:
        """The text of the answer. The service is asked for JSON, but nothing is checked here."""
        request = {
            "model": self.settings.name,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": question},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        problem = ""
        for wait in (0, *self.waits):
            time.sleep(wait)
            self.before_request()
            try:
                response = httpx2.post(
                    f"{self.settings.base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.key}"},
                    json=request,
                    timeout=self.time_limit,
                )
            except httpx2.TimeoutException:
                problem = "didn't answer in time"
                continue
            except httpx2.TransportError:
                problem = "couldn't be reached"
                continue
            if response.status_code == 429 and "PerDay" in response.text:
                raise DailyLimitError("the daily limit of the model service is used up")
            if response.status_code not in TRY_AGAIN:
                return text_of(response)
            problem = f"answered with HTTP {response.status_code}"
        raise ModelError(f"the model service {problem}")


def text_of(response: httpx2.Response) -> str:
    if response.status_code != 200:
        raise ModelError(
            f"the model service refused the request with HTTP {response.status_code}. "
            "Please check the key, the address and the name of the model"
        )
    try:
        text = response.json()["choices"][0]["message"]["content"]
    except (ValueError, LookupError, TypeError):
        text = None
    if not isinstance(text, str):
        raise ModelError("the answer of the model service has an unknown format")
    return text
