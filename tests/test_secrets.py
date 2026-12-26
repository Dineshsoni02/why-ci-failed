import time

import pytest

from why_ci_failed.secrets import REMOVED, remove_secrets

# The examples are put together here, so that no scanner takes this file for a leak.
LETTERS = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0"
HEX = "0123456789abcdef" * 4


@pytest.mark.parametrize(
    ("before", "secret", "after"),
    [
        ("remote: ", "ghp_" + LETTERS, " refused"),
        ("remote: ", "github_pat_" + LETTERS, ""),
        ("using ", "glpat-" + LETTERS[:20], ""),
        ("key ", "AKIA" + "ABCDEFGH12345678", " not found"),
        ("key=", "AIza" + LETTERS[:35], ""),
        ("posting with ", "xoxb-" + "123456789012-" + LETTERS[:24], ""),
        ("charge: ", "sk_live_" + LETTERS[:24], ""),
        ("model: ", "sk-" + "ant-api03-" + LETTERS, ""),
        ("login ", "hf_" + LETTERS[:34], ""),
        ("//registry.npmjs.org/:_authToken=", "npm_" + LETTERS[:36], ""),
        ("Cookie: session=", "eyJhbGciOiJI." + "eyJzdWIiOiIx." + LETTERS[:20], "; path=/"),
        ("sha: ", HEX[:40], ""),
        ("nonce ", LETTERS, " sent"),
        ("git clone https://", "bot:hunter2", "@example.org/shop.git"),
        ("git push https://", LETTERS[:12], "@example.org/shop.git"),
        ("> Authorization: ", "Basic Ym90Omh1bnRlcjI=", ""),
        ("export DB_PASSWORD=", "correct-horse", ""),
        ('{"api_key": "', "abc123", '", "user": "bot"}'),
        ("deploy --access-token ", "abc123def", " --region eu"),
    ],
)
def test_secrets_are_removed(before: str, secret: str, after: str) -> None:
    assert remove_secrets([before + secret + after]) == [before + REMOVED + after]


@pytest.mark.parametrize(
    "text",
    [
        "SyntaxError: Unexpected token: operator (=)",
        "test_password_is_required (tests.test_login.LoginTest) ... FAIL",
        "Invalid token at line 12",
        "$ export GITHUB_TOKEN=[secure]",
        "TOKEN: ***",
        "Cloning git@github.com:shop/cart.git",
        "Cloning ssh://git@github.com/shop/cart.git",
        "testShouldReturn404WhenTheCartOfTheCustomerIsUnknown FAILED",
        "Error: Cannot find module '@babel/plugin-proposal-object-rest-spread'",
        "https://registry.npmjs.org/@babel/core/-/core-7.1.0.tgz: 404 Not Found",
    ],
)
def test_ordinary_lines_stay_as_they_are(text: str) -> None:
    assert remove_secrets([text]) == [text]


@pytest.mark.parametrize("part", ["x", "-", "token", "QUJDREVGR0hJSktM"])
def test_a_very_long_word_takes_no_time(part: str) -> None:
    started = time.perf_counter()
    remove_secrets([part * (3000 // len(part))])
    assert time.perf_counter() - started < 0.2


def test_private_key_is_removed_line_by_line() -> None:
    begin, end = ("-----" + word + " RSA PRIVATE KEY-----" for word in ("BEGIN", "END"))
    log = ["$ cat key", begin, "MIIBOgIBAAJBALe7/hs26gV3", "", "Fg==", end, "error: bad key"]
    assert remove_secrets(log) == ["$ cat key", *[REMOVED] * 5, "error: bad key"]


def test_key_that_never_ends_does_not_hide_the_rest_of_the_log() -> None:
    begin = "-----BEGIN " + "PRIVATE KEY-----"
    assert remove_secrets([f"key: {begin}\\nMIIB", "error: bad key"]) == [
        f"key: {REMOVED}",
        "error: bad key",
    ]
