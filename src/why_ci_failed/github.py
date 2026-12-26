"""Gets the log of a failed GitHub Actions job through the `gh` command.

GitHub shows logs only to people who are logged in, even for public repositories. `gh` takes care of
that, so this tool never sees a password or token.
"""

import json
import re
import subprocess
from dataclasses import dataclass

ADDRESS = re.compile(
    r"https://github\.com/(?P<repository>[\w-][\w.-]*/[\w.-]+)/actions/runs/(?P<run>\d+)"
    r"(?:/attempts/(?P<attempt>\d+))?(?:/job/(?P<job>\d+))?/?(?:[?#].*)?"
)
TIME_LIMIT = 60
"""Seconds for one request."""
ALLOW_COLOURS = "--allow-escape-sequences"
"""Newer versions of gh want this for text with colour codes. Older ones don't know it."""


class GitHubError(Exception):
    """The message is for the user."""


@dataclass(frozen=True)
class Job:
    name: str
    address: str


@dataclass(frozen=True)
class JobLog:
    job: Job
    data: bytes
    other_failed_jobs: list[Job]


def is_address(text: str) -> bool:
    return text.startswith(("https://", "http://"))


def download(address: str) -> JobLog:
    """The log of the job in the address, or of the first job that failed."""
    match = ADDRESS.fullmatch(address.strip())
    if not match:
        raise GitHubError(
            "This isn't the address of a GitHub Actions run. It should look like "
            "https://github.com/owner/repository/actions/runs/123456789."
        )
    repository = f"repos/{match['repository']}"
    # What is read here may be sent to a model service later.
    if gh(repository, "--jq", ".private").strip() != b"false":
        raise GitHubError(
            "This repository is private. Save the log as a file to look at it, and mind that "
            "a language model gets to see parts of it if one is set up."
        )

    attempt = f"/attempts/{match['attempt']}" if match["attempt"] else ""
    pages = gh(
        f"{repository}/actions/runs/{match['run']}{attempt}/jobs?per_page=100",
        "--paginate",
        "--jq",
        ".jobs[] | {id, name, conclusion, html_url}",
    )
    jobs = [json.loads(line) for line in pages.splitlines()]
    if not jobs:
        raise GitHubError("This run has no jobs. Often that's a mistake in the workflow file.")
    failed = [job for job in jobs if job["conclusion"] in ("failure", "timed_out")]
    if match["job"]:
        chosen = next((job for job in jobs if job["id"] == int(match["job"])), None)
        if chosen is None:
            raise GitHubError("This run has no such job.")
    elif failed:
        chosen = failed[0]
    else:
        raise GitHubError("No job of this run has failed.")

    return JobLog(
        job=Job(chosen["name"], chosen["html_url"]),
        data=gh(f"{repository}/actions/jobs/{chosen['id']}/logs"),
        other_failed_jobs=[Job(j["name"], j["html_url"]) for j in failed if j is not chosen],
    )


def gh(path: str, *options: str) -> bytes:
    try:
        done = subprocess.run(
            ["gh", "api", path, *options], capture_output=True, timeout=TIME_LIMIT, check=True
        )
    except FileNotFoundError:
        raise GitHubError(
            "Reading a run from GitHub needs the gh command from https://cli.github.com. "
            "Without it, save the log as a file."
        ) from None
    except subprocess.TimeoutExpired:
        raise GitHubError("GitHub didn't answer in time. Please try again.") from None
    except subprocess.CalledProcessError as error:
        message = error.stderr.decode("utf-8", "replace")
        if ALLOW_COLOURS in message and ALLOW_COLOURS not in options:
            return gh(path, ALLOW_COLOURS, *options)
        raise GitHubError(explain(message)) from None
    return done.stdout


def explain(message: str) -> str:
    if "HTTP 404" in message:
        return "GitHub doesn't know this run, or you can't see it."
    if "HTTP 410" in message:
        return "GitHub has deleted this log. It keeps them for a limited time, usually 90 days."
    if "gh auth login" in message:
        return "Please log in with: gh auth login"
    return f"GitHub refused the request: {message.strip()}"
