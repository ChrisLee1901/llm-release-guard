"""A slower canary for the drills: a proxy in front of its server that waits and says that it waited.

python scripts/slow.py --upstream http://127.0.0.1:8082 --factor 3 --port 8083

After each answer it waits (factor - 1) times what the server reported, and adds the time it really waited to
timings.predicted_ms. Nothing else in the answer, and no threshold, is changed.
"""

import argparse
import http.client
import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TIMEOUT = 600  # the warm-up call of a new GPU takes minutes


def server(upstream, factor, host, port, sleep=time.sleep, clock=time.monotonic):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # type: ignore[override]
            pass

        def forward(self, data):
            request = urllib.request.Request(upstream + self.path, data, {"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
                    code, body = r.status, r.read()
            except urllib.error.HTTPError as e:
                code, body = e.code, e.read()
            except (OSError, http.client.HTTPException):
                self.close_connection = True  # an upstream that is gone stays gone
                return self.connection.close()
            if data is not None and code == 200:
                reply = json.loads(body)
                if timings := reply.get("timings"):
                    start = clock()
                    sleep((factor - 1) * (timings["prompt_ms"] + timings["predicted_ms"]) / 1000)
                    timings["predicted_ms"] += (clock() - start) * 1000
                    body = json.dumps(reply).encode()
            with suppress(OSError):  # the caller gave up
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        def do_GET(self):
            self.forward(None)

        def do_POST(self):
            self.forward(self.rfile.read(int(self.headers["Content-Length"])))

    return ThreadingHTTPServer((host, port), Handler)


@contextmanager
def proxy(upstream, factor, **options) -> Iterator[str]:
    http_server = server(upstream, factor, "127.0.0.1", 0, **options)
    threading.Thread(target=http_server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield f"http://127.0.0.1:{http_server.server_port}"
    finally:
        http_server.shutdown()
        http_server.server_close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="A proxy that makes a model server slower.")
    parser.add_argument("--upstream", required=True)
    parser.add_argument("--factor", type=float, default=3)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args(argv)
    server(args.upstream, args.factor, args.host, args.port).serve_forever()


if __name__ == "__main__":
    main()
