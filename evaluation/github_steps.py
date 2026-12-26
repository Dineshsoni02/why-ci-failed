"""Checks on today's GitHub Actions logs whether the tool finds the step that failed.

python -m evaluation.github_steps

LogChunks has only logs of Travis CI. This looks at the newest failed runs of well-known public
repositories and compares the step that the tool reads out of the log with the step that GitHub
itself reports as failed. It needs the gh command, and it finds other runs every day.
"""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

from evaluation.score import RESULTS
from why_ci_failed.github import GitHubError, gh
from why_ci_failed.log import decode, read_log
from why_ci_failed.step import failed_step

REPOSITORIES = """
angular/angular apache/kafka astral-sh/ruff cypress-io/cypress denoland/deno django/django
dotnet/runtime elastic/elasticsearch facebook/react fastapi/fastapi flutter/flutter
golang/vscode-go grafana/grafana hashicorp/terraform home-assistant/core huggingface/transformers
kubernetes/minikube laravel/framework microsoft/vscode mui/material-ui nodejs/node numpy/numpy
pandas-dev/pandas pnpm/pnpm prometheus/prometheus psf/black python/cpython pytorch/vision
rails/rails rust-lang/cargo scikit-learn/scikit-learn scipy/scipy spring-projects/spring-boot
storybookjs/storybook sveltejs/svelte symfony/symfony tokio-rs/tokio vercel/next.js vitejs/vite
""".split()  # noqa: SIM905
WORKFLOWS = 2
"""How many workflows of a repository are looked at, with one failed run each."""

TIME = re.compile(r"\ufeff?(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.\d+Z")
Json = dict[str, Any]


def main() -> None:
    results = []
    for repository in REPOSITORIES:
        for job in failed_jobs(repository):
            try:
                log = gh(f"repos/{repository}/actions/jobs/{job['id']}/logs")
            except GitHubError as error:
                print(f"{job['html_url']}: {error}")
                continue
            results.append({"job": job["html_url"], "same_step": is_same_step(log, job["steps"])})
            print(f"{job['html_url']}: {results[-1]['same_step']}")

    same = sum(bool(result["same_step"]) for result in results)
    print(f"The same step in {same} of {len(results)} jobs")
    summary = {
        "date": datetime.now(UTC).date().isoformat(),
        "jobs": len(results),
        "same_step": same,
        "results": results,
    }
    text = json.dumps(summary, indent=1) + "\n"
    (RESULTS / "github-steps.json").write_text(text, encoding="utf-8", newline="\n")


def failed_jobs(repository: str) -> Iterator[Json]:
    """The first failed job of the newest failed run, for some workflows of the repository."""
    runs = f"repos/{repository}/actions/runs"
    newest: dict[int, int] = {}
    for run in gh_lines(f"{runs}?status=failure&per_page=30", ".workflow_runs[]"):
        newest.setdefault(run["workflow_id"], run["id"])
    found = 0
    for run_id in newest.values():
        jobs = gh_lines(f"{runs}/{run_id}/jobs?per_page=100", ".jobs[]")
        failed = [job for job in jobs if any(is_failed(step) for step in job["steps"])]
        if failed:
            yield failed[0]
            found += 1
        if found == WORKFLOWS:
            return


def gh_lines(path: str, query: str) -> list[Json]:
    try:
        return [json.loads(line) for line in gh(path, "--jq", query).splitlines()]
    except GitHubError as error:
        print(f"{path}: {error}")
        return []


def is_failed(step: Json) -> bool:
    return bool(step["conclusion"] == "failure")


def is_same_step(log: bytes, steps: list[Json]) -> bool:
    """Whether the found step ended while the step ran that GitHub reports as failed."""
    last = failed_step(read_log(log)).lines[-1].number
    times = [TIME.match(line) for line in decode(log).split("\n")[:last]]
    ended = datetime.fromisoformat([time[1] for time in times if time][-1] + "Z")
    step = next(step for step in steps if is_failed(step))
    started, completed = (
        datetime.fromisoformat(step[key]) for key in ("started_at", "completed_at")
    )
    # GitHub's times of the steps are cut to whole seconds.
    return started <= ended <= completed + timedelta(seconds=1)


if __name__ == "__main__":
    main()
