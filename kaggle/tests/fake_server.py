"""Stands in for llama-server: --list-devices, /health and a deterministic chat reply."""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

if "--list-devices" in sys.argv:
    print("Available devices:")
    for i in range(int(os.environ.get("FAKE_GPUS", "2"))):
        print(f"  CUDA{i}: Tesla T4 (14911 MiB, 14806 MiB free)")
    sys.exit()


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200, {"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        content = body["messages"][-1]["content"]
        if content == "bad":
            return self.reply(400, {"error": "no schema"})
        if content == "hang":
            time.sleep(60)
        if content == "die":
            os._exit(3)
        self.reply(200, {
            "choices": [{"message": {"content": content.upper()}, "finish_reason": "stop"}],
            "usage": {"completion_tokens": 3},
            "timings": {"prompt_ms": 1.5, "predicted_ms": 2.0, "cache_n": 7},
        })


HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
