"""A stand-in for a model service: a real server on this computer that gives prepared replies."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any

from why_ci_failed.model import Settings


@dataclass(frozen=True)
class Reply:
    content: str = ""
    status: int = 200
    body: str | None = None
    """Sent instead of a chat answer with the content."""
    delay: float = 0


@dataclass
class StandIn:
    settings: Settings
    replies: list[Reply] = field(default_factory=list)
    requests: list[dict[str, Any]] = field(default_factory=list)
    keys: list[str | None] = field(default_factory=list)


@contextmanager
def running_stand_in() -> Iterator[StandIn]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            service.requests.append(json.loads(self.rfile.read(length)))
            service.keys.append(self.headers["Authorization"])
            reply = service.replies.pop(0)
            time.sleep(reply.delay)
            chat = {"choices": [{"message": {"role": "assistant", "content": reply.content}}]}
            body = (json.dumps(chat) if reply.body is None else reply.body).encode()
            self.send_response(reply.status if self.path == "/v1/chat/completions" else 404)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *arguments: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    address = f"http://127.0.0.1:{server.server_port}/v1"
    service = StandIn(Settings("key-of-the-test", address, "stand-in-model"))
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield service
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
