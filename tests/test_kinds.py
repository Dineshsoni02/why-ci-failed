import pytest

from why_ci_failed.kinds import guess_kind


@pytest.mark.parametrize(
    ("command", "line", "kind"),
    [
        ("npm test", "  1 failing", "test"),
        ("make", "--- FAIL: TestCart (0.00s)", "test"),
        ("make", "cart.c:12:5: error: expected ';' before 'return'", "build"),
        ("./ci.sh", "make: *** [Makefile:7: cart.o] Error 1", "build"),
        ("npm test", "Error: Cannot find module 'left-pad'", "dependency"),
        ("make deps", "ERROR: No matching distribution found for cart==9.9", "dependency"),
        ("npm run lint", "  12:5  error  'cart' is not defined  no-undef", "style check"),
        ("oxfmt", "-  border: 0", "style check"),
        ("make", "cart.py:3:101: E501 Line too long (120 > 100)", "style check"),
        ("npm ci", "npm ERR! network connect ECONNREFUSED 10.0.0.1:4873", "network"),
        ("curl -f $URL", "curl: (22) The requested URL returned error: 503", "network"),
        ("npm test", "No output has been received in the last 10m0s", "time limit"),
        (
            "npm run lint",
            "ssh: connect to host example.org port 22: Connection timed out",
            "time limit",
        ),
        ("npm test", "Segmentation fault", "test"),
        ("make --format=short", "Segmentation fault", "build"),
        ("./release.sh", "The tag v2 is already there.", "other"),
    ],
)
def test_kind_of_failure(command: str, line: str, kind: str) -> None:
    assert guess_kind(command, [line]) == kind


def test_first_line_that_says_something_decides() -> None:
    lines = ["Uploading the report", "curl: (6) Could not resolve host: example.org", "1 failing"]
    assert guess_kind("make", lines) == "network"
