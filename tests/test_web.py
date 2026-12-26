import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.stand_in import Reply, StandIn
from why_ci_failed import report, web
from why_ci_failed.github import GitHubError, Job, JobLog
from why_ci_failed.model import Model
from why_ci_failed.web import EXAMPLES, create_app, with_code

LOG = b'$ make\ncart.c:12:5: error: <b> & co\nThe command "make" exited with 2.\n'


@pytest.fixture
def page() -> Iterator[TestClient]:
    with TestClient(create_app(None)) as client:
        yield client


def upload(page: TestClient, name: str, data: bytes) -> tuple[int, str]:
    response = page.post("/file", files={"log": (name, data)})
    return response.status_code, response.text


def test_start_page_offers_files_runs_and_examples(page: TestClient) -> None:
    response = page.get("/")
    assert response.status_code == 200
    assert 'type="file"' in response.text
    assert 'name="address"' in response.text
    assert all(f'href="/examples/{name}"' in response.text for name in EXAMPLES)
    assert "nothing leaves this computer" in response.text


@pytest.mark.parametrize("name", EXAMPLES)
def test_examples(page: TestClient, name: str) -> None:
    response = page.get(f"/examples/{name}")
    assert response.status_code == 200
    assert "found without a language model" in response.text


def test_unknown_example(page: TestClient) -> None:
    assert page.get("/examples/nothing").status_code == 404


def test_uploaded_log_is_explained_and_escaped(page: TestClient) -> None:
    status, text = upload(page, "<i>.log", LOG)
    assert status == 200
    assert "<mark>cart.c:12:5: error: &lt;b&gt; &amp; co</mark>" in text
    assert "<b>" not in text
    assert "<i>" not in text


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "This log is empty."),
        (b"\n \n", "This log is empty."),
        (b"PK\x03\x04", "This is a ZIP archive."),
        (b"\x89PNG\x00\x01", "This isn&#39;t a text file."),
    ],
)
def test_files_that_are_no_logs(page: TestClient, data: bytes, message: str) -> None:
    status, text = upload(page, "build.log", data)
    assert status == 400
    assert message in text


def test_file_that_is_too_large(page: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web, "LARGEST_FILE", 10)
    assert "larger than" in upload(page, "build.log", LOG)[1]


def test_form_without_a_file(page: TestClient) -> None:
    # This is what a browser sends when no file was chosen.
    body = b'--x\r\nContent-Disposition: form-data; name="log"; filename=""\r\n\r\n\r\n--x--\r\n'
    response = page.post(
        "/file", content=body, headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert response.status_code == 400
    assert "Please choose a log file first." in response.text


def test_run_on_github(page: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    jobs = [Job(name, f"https://github.com/shop/cart/{name}") for name in ("tests", "lint")]
    monkeypatch.setattr(report, "download", lambda _: JobLog(jobs[0], LOG, jobs[1:]))
    text = page.post("/run", data={"address": "https://github.com/…"}).text
    assert '<a href="https://github.com/shop/cart/tests">tests</a>' in text
    assert '<a href="https://github.com/shop/cart/lint">lint</a>' in text


def test_problem_with_github_keeps_the_address(
    page: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def download(_: str) -> JobLog:
        raise GitHubError("GitHub has deleted this log.")

    monkeypatch.setattr(report, "download", download)
    response = page.post("/run", data={"address": 'https://"x'})
    assert response.status_code == 400
    assert "GitHub has deleted this log." in response.text
    assert 'value="https://&#34;x"' in response.text


def test_whole_way_with_a_model(service: StandIn) -> None:
    answer = {
        "first_line": 2,
        "last_line": 2,
        "sentence": "The compiler stopped at `cart.c:12:5`.",
        "kind": "build",
        "sure": True,
    }
    service.replies = [Reply(json.dumps(answer))]
    with TestClient(create_app(Model(service.settings))) as page:
        assert "stand-in-model gets to see at most 150 lines" in page.get("/").text
        text = upload(page, "build.log", LOG)[1]
    assert "The compiler stopped at <code>cart.c:12:5</code>." in text
    assert "The language model stand-in-model chose these lines." in text
    assert "2: cart.c:12:5: error: <b> & co" in service.requests[0]["messages"][1]["content"]


@pytest.mark.parametrize(
    ("sentence", "html"),
    [
        ("`a<b` is <wrong>", "<code>a&lt;b</code> is &lt;wrong&gt;"),
        ("a stray ` stays", "a stray ` stays"),
    ],
)
def test_backticks_become_code(sentence: str, html: str) -> None:
    assert with_code(sentence) == html
