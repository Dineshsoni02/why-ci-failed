"""The web page. It runs on the computer of the person who uses it, and it keeps nothing."""

from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup, escape

from why_ci_failed.explain import Answers
from why_ci_failed.github import GitHubError
from why_ci_failed.log import NotALogError, shorten
from why_ci_failed.report import LONGEST_LINE, Report, report_on_file, report_on_run

HERE = Path(__file__).parent
LARGEST_FILE = 20_000_000
EXAMPLES = {
    "pandoc": "A compiler warning that counts as an error",
    "finagle": "A failed test between other messages that look like errors",
    "caffe": "A library that is too old",
}


def create_app(model: Answers | None) -> FastAPI:
    app = FastAPI(title="why-ci-failed", openapi_url=None)
    app.mount("/static", StaticFiles(directory=HERE / "static"))
    templates = Jinja2Templates(directory=HERE / "templates")
    templates.env.filters["code"] = with_code
    templates.env.filters["shorten"] = lambda text: shorten(text, LONGEST_LINE)

    def page(
        request: Request,
        report: Report | None = None,
        error: str = "",
        address: str = "",
    ) -> Response:
        return templates.TemplateResponse(
            request,
            "page.html",
            {
                "report": report,
                "error": error,
                "address": address,
                "model": model.name if model else None,
                "examples": EXAMPLES,
            },
            status_code=400 if error else 200,
        )

    @app.get("/")
    def start(request: Request) -> Response:
        return page(request)

    @app.post("/file")
    def explain_file(request: Request, log: UploadFile | None = None) -> Response:
        if log is None or not log.filename:
            return page(request, error="Please choose a log file first.")
        data = log.file.read(LARGEST_FILE + 1)
        if len(data) > LARGEST_FILE:
            return page(request, error="This file is larger than 20 MB.")
        try:
            return page(request, report_on_file(log.filename, data, model))
        except NotALogError as error:
            return page(request, error=str(error))

    @app.post("/run")
    def explain_run(request: Request, address: Annotated[str, Form()] = "") -> Response:
        try:
            return page(request, report_on_run(address, model), address=address)
        except (GitHubError, NotALogError) as error:
            return page(request, error=str(error), address=address)

    @app.get("/examples/{name}")
    def explain_example(request: Request, name: str) -> Response:
        if name not in EXAMPLES:
            raise HTTPException(404)
        data = (HERE / "examples" / f"{name}.log").read_bytes()
        return page(request, report_on_file(f"{name}.log", data, model))

    return app


def with_code(sentence: str) -> Markup:
    """The sentence as HTML, with the parts between `backticks` as code."""
    parts = sentence.split("`")
    if len(parts) % 2 == 0:
        return escape(sentence)
    return Markup("").join(
        Markup("<code>{}</code>").format(part) if i % 2 else escape(part)
        for i, part in enumerate(parts)
    )
