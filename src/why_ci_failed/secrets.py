"""Takes out what looks like a password, a token or a key, before a model service gets to see it.

CI services hide the secrets that they know about. This is for the others. It goes by looks, so it
can miss some. It also takes out harmless commit hashes, because old GitHub tokens look the same.
"""

import re
from collections.abc import Sequence

REMOVED = "[removed]"

SECRET = re.compile(
    r"""
    \b(?:
        gh[pousr]_[A-Za-z0-9]{30,} | github_pat_\w{22,}   # GitHub
      | glpat-[\w-]{20,}                                  # GitLab
      | (?:AKIA|ASIA)[0-9A-Z]{16}                         # AWS
      | AIza[\w-]{30,} | ya29\.[\w.-]{20,}                # Google
      | xox[a-z]-[\w-]{10,}                               # Slack
      | [rs]k_(?:live|test)_\w{16,}                       # Stripe
      | sk-[\w-]{20,}                                     # OpenAI, Anthropic
      | hf_[A-Za-z0-9]{30,}                               # Hugging Face
      | npm_[A-Za-z0-9]{30,} | pypi-[\w-]{50,}            # npm, PyPI
      | eyJ[\w-]{8,}\.eyJ[\w-]{8,}\.[\w-]*                # JSON web tokens
      | [0-9a-fA-F]{32,}                                  # hashes and older tokens
    )
    | (?<=://)(?!git@)[^\s/@"']+(?=@)                     # https://user:password@example.org
    | (?i:(?<=authorization:\ )|(?<=authorization:))(?:\w+\ )?[^\s"']+
    """,
    re.VERBOSE,
)
SECRET_NAME = r"(?:token|secret|passw(?:or)?d|passphrase|(?:api|access|private|auth)[_-]?key)"
# DB_PASSWORD=..., "api_key": "...", --token ..., but not "Unexpected token: }" and not the stars
# or the "[secure]" that a CI service has already put there. The limits keep this fast on lines
# with a very long word, such as a minified script.
NAMED_SECRET = re.compile(
    rf"""(?ix)
    (?P<name>
        (?<!unexpected\ ) {SECRET_NAME} \w{{0,30}} ["']? \s? [=:] \s? ["']?
      | (?<![\w-]) --[\w-]{{0,30}}? {SECRET_NAME} \s
    )
    (?!\*\*\*|\[secure\]|\[removed\]|\$|<)
    [^\s"',;]{{6,}}
    """
)
LONG_WORD = re.compile(r"[A-Za-z0-9+=_-]{32,}")
KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?P<end>-----END [A-Z ]*PRIVATE KEY-----|$)"
)
INSIDE_KEY = re.compile(r"\s*(?:[A-Za-z0-9+/=]*|-----END .*|(?:Proc-Type|DEK-Info): .*)")


def remove_secrets(texts: Sequence[str]) -> list[str]:
    """The same number of lines, with a marker in place of everything that looks like a secret."""
    result = []
    in_key = False
    for text in texts:
        if in_key and INSIDE_KEY.fullmatch(text):
            result.append(REMOVED)
            continue
        key = KEY.search(text)
        in_key = key is not None and not key["end"]
        text = KEY.sub(REMOVED, text)
        text = SECRET.sub(REMOVED, text)
        text = NAMED_SECRET.sub(rf"\g<name>{REMOVED}", text)
        result.append(LONG_WORD.sub(lambda word: REMOVED if is_random(word[0]) else word[0], text))
    return result


def is_random(word: str) -> bool:
    """Digits at several places between small and capital letters, unlike in a long test name."""
    return bool(
        re.search(r"[a-z]", word)
        and re.search(r"[A-Z]", word)
        and len(re.findall(r"\d+", word)) >= 3
    )
