import json
import subprocess
from collections.abc import Callable

import pytest

from why_ci_failed.github import GitHubError, Job, download

RUN = "https://github.com/shop/cart/actions/runs/7"
LOG = b"2026-01-02T03:04:05.0000000Z error: a semicolon is missing\n"


def job(number: int, conclusion: str) -> dict[str, object]:
    address = f"{RUN}/job/{number}"
    return {"id": number, "name": f"job {number}", "conclusion": conclusion, "html_url": address}


class Gh:
    """Stands in for the gh command. It knows one public repository and records the requests."""

    def __init__(self) -> None:
        self.private = False
        self.jobs = [job(1, "success"), job(2, "failure"), job(3, "failure")]
        self.requests: list[list[str]] = []
        self.wants_flag = False

    def run(self, command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        assert command[:2] == ["gh", "api"]
        self.requests.append(command[2:])
        path = command[2]
        if path == "repos/shop/cart":
            output = json.dumps(self.private).encode()
        elif path.startswith(
            ("repos/shop/cart/actions/runs/7/", "repos/shop/cart/actions/runs/8/")
        ):
            output = "\n".join(json.dumps(job) for job in self.jobs).encode()
        elif path.startswith("repos/shop/cart/actions/jobs/"):
            if self.wants_flag and "--allow-escape-sequences" not in command:
                raise failure("pass --allow-escape-sequences to output it anyway")
            output = LOG
        else:
            raise failure("gh: Not Found (HTTP 404)")
        return subprocess.CompletedProcess(command, 0, output)


def failure(message: str) -> subprocess.CalledProcessError:
    return subprocess.CalledProcessError(1, "gh", stderr=message.encode())


@pytest.fixture
def gh(monkeypatch: pytest.MonkeyPatch) -> Gh:
    stand_in = Gh()
    monkeypatch.setattr(subprocess, "run", stand_in.run)
    return stand_in


def test_first_failed_job_is_taken_and_the_others_are_named(gh: Gh) -> None:
    found = download(RUN)
    assert found.job == Job("job 2", f"{RUN}/job/2")
    assert found.data == LOG
    assert found.other_failed_jobs == [Job("job 3", f"{RUN}/job/3")]
    assert gh.requests[-1] == ["repos/shop/cart/actions/jobs/2/logs"]


@pytest.mark.parametrize(
    "address", [f"{RUN}/job/3", f"{RUN}/job/3?pr=12", f"{RUN}/job/3#step:4:56", f" {RUN}/job/3/ "]
)
def test_job_in_the_address_is_taken(gh: Gh, address: str) -> None:
    assert download(address).job.name == "job 3"


def test_attempt_in_the_address_is_used(gh: Gh) -> None:
    download(f"{RUN}/attempts/2")
    assert gh.requests[1][0] == "repos/shop/cart/actions/runs/7/attempts/2/jobs?per_page=100"


def test_newer_gh_needs_a_flag_for_colours(gh: Gh) -> None:
    gh.wants_flag = True
    assert download(RUN).data == LOG


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/shop/cart",
        "https://github.com/shop/cart/pull/12",
        "https://example.org/shop/cart/actions/runs/7",
        "https://github.com/shop/cart/actions/runs/7;rm -rf",
        "https://github.com/shop/cart/actions/runs/7/../../../../user",
        "https://github.com/--method/cart/actions/runs/",
        "",
    ],
)
def test_other_addresses_are_refused_without_a_request(gh: Gh, address: str) -> None:
    with pytest.raises(GitHubError, match="isn't the address of a GitHub Actions run"):
        download(address)
    assert gh.requests == []


def test_private_repository_is_refused_before_anything_else(gh: Gh) -> None:
    gh.private = True
    with pytest.raises(GitHubError, match="private"):
        download(RUN)
    assert len(gh.requests) == 1


@pytest.mark.parametrize(
    ("jobs", "message"),
    [
        ([], "has no jobs"),
        ([job(1, "success"), job(2, "cancelled")], "No job of this run has failed"),
    ],
)
def test_run_without_a_failed_job(gh: Gh, jobs: list[dict[str, object]], message: str) -> None:
    gh.jobs = jobs
    with pytest.raises(GitHubError, match=message):
        download(RUN)


def test_unknown_job(gh: Gh) -> None:
    with pytest.raises(GitHubError, match="no such job"):
        download(f"{RUN}/job/99")


def raises(error: Exception) -> Callable[..., None]:
    def run(*_: object, **__: object) -> None:
        raise error

    return run


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (FileNotFoundError(), "needs the gh command"),
        (subprocess.TimeoutExpired("gh", 60), "didn't answer in time"),
        (failure("gh: Not Found (HTTP 404)"), "doesn't know this run"),
        (failure("gh: Gone (HTTP 410)"), "has deleted this log"),
        (failure("To get started, please run:  gh auth login"), "Please log in"),
        (failure("gh: rate limit exceeded (HTTP 403)"), "refused the request: gh: rate limit"),
    ],
)
def test_problems_are_explained(
    monkeypatch: pytest.MonkeyPatch, error: Exception, message: str
) -> None:
    monkeypatch.setattr(subprocess, "run", raises(error))
    with pytest.raises(GitHubError, match=message):
        download(RUN)
