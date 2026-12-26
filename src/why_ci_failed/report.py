"""Reads a log from a file or from GitHub and explains it. The command and the web page use this."""

from collections.abc import Sequence
from dataclasses import dataclass

from why_ci_failed.explain import Answers, Explanation, explain
from why_ci_failed.github import Job, download
from why_ci_failed.log import read_log

LONGEST_LINE = 1000
"""Nobody reads a line further than this, and some logs have lines with a whole program."""


@dataclass(frozen=True)
class Report:
    name: str
    length: int
    """How many lines the whole log has."""
    explanation: Explanation
    job: Job | None = None
    other_failed_jobs: Sequence[Job] = ()


def report_on_file(name: str, data: bytes, model: Answers | None) -> Report:
    log = read_log(data)
    return Report(name, len(log), explain(log, model))


def report_on_run(address: str, model: Answers | None) -> Report:
    found = download(address)
    log = read_log(found.data)
    return Report(found.job.name, len(log), explain(log, model), found.job, found.other_failed_jobs)
