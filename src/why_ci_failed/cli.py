"""The command: why-ci-failed LOG"""

import argparse
import io
import sys
from pathlib import Path

import uvicorn

from why_ci_failed.explain import Answers
from why_ci_failed.github import GitHubError, is_address
from why_ci_failed.log import Line, NotALogError, shorten
from why_ci_failed.model import Model, settings_from_environment
from why_ci_failed.report import LONGEST_LINE, Report, report_on_file, report_on_run
from why_ci_failed.web import create_app


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="why-ci-failed",
        description="Shows the few lines of a build log that explain why the build failed.",
        epilog="With GEMINI_API_KEY set, a language model chooses the lines and describes the "
        "failure. It gets to see at most 150 lines of the step that failed.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "log",
        nargs="?",
        help="a file, - for the standard input, or the address of a failed GitHub Actions run",
    )
    source.add_argument("--web", action="store_true", help="start the web page on this computer")
    parser.add_argument("--port", type=int, default=8600, help="for the web page (default: 8600)")
    parser.add_argument("--no-model", action="store_true", help="don't ask a language model")
    arguments = parser.parse_args()

    settings = None if arguments.no_model else settings_from_environment()
    model = Model(settings) if settings else None
    if arguments.web:
        uvicorn.run(create_app(model), host="127.0.0.1", port=arguments.port, log_level="warning")
        return
    try:
        report = read(arguments.log, model)
    except (GitHubError, NotALogError, OSError) as error:
        sys.exit(f"why-ci-failed: {error}")
    # Without this, Windows uses an older character set as soon as the output goes to a file.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    print(as_text(report))


def read(log: str, model: Answers | None) -> Report:
    if is_address(log):
        return report_on_run(log, model)
    if log == "-":
        return report_on_file("The log", sys.stdin.buffer.read(), model)
    return report_on_file(log, Path(log).read_bytes(), model)


def as_text(report: Report) -> str:
    found = report.explanation
    width = len(str(report.length))

    def numbered(line: Line, mark: str = " ") -> str:
        return f"{mark} {line.number:>{width}}  {shorten(line.text, LONGEST_LINE)}".rstrip()

    output = [
        found.sentence,
        "",
        f"Kind of failure:  {found.kind}",
        f"Confidence:       {'sure' if found.sure else 'not sure'}",
        f"Failed step:      {found.command or 'unknown'}",
    ]
    if report.job:
        output.append(f"Failed job:       {report.job.name}, {report.job.address}")
    output.append("")
    for line in found.lines:
        output.append(numbered(line, ">" if found.first <= line.number <= found.last else " "))
    output.append("")
    if not found.sure and found.elsewhere:
        output.append("If this isn't the reason, it could be one of these lines:")
        output += [numbered(line) for line in found.elsewhere]
        output.append("")
    output.append(f"{report.name} has {report.length:,} lines. {found.how}")
    if report.other_failed_jobs:
        output.append("Other jobs of this run failed as well:")
        output += [f"  {job.name}, {job.address}" for job in report.other_failed_jobs]
    return "\n".join(output)
