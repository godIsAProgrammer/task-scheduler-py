from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os

from .router import TaskSchedulerRouter


class RequestHandler(BaseHTTPRequestHandler):
    router = TaskSchedulerRouter()

    def do_GET(self) -> None:  # noqa: N802 - http.server 使用固定方法名
        self.router.handle(self)

    def do_POST(self) -> None:  # noqa: N802
        self.router.handle(self)

    def log_message(self, format: str, *args) -> None:
        print("%s - %s" % (self.address_string(), format % args))


def main() -> None:
    port = int(os.environ.get("PORT", "8793"))
    server = ThreadingHTTPServer(("0.0.0.0", port), RequestHandler)
    print(f"task-scheduler-py listening on {port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
