"""Stands in for llama-server: --list-devices, /health and deterministic replies.

A prompt from experiment.py gets the right answer from the data files, damaged the way its variant would damage it.
"""

import hashlib
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

if "--list-devices" in sys.argv:
    print("Available devices:")
    for i in range(int(os.environ.get("FAKE_GPUS", "2"))):
        print(f"  CUDA{i}: Tesla T4 (14911 MiB, 14806 MiB free)")
    sys.exit()


MODEL = Path(sys.argv[sys.argv.index("-m") + 1]).name
ANSWERS = {}
for part in ("smoke", "offline100"):
    for line in (Path(__file__).parents[1] / "data" / f"{part}.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        ANSWERS[r["input"]] = r["expected"]


def answer(text, body):
    """text: the whole prompt, special tokens included when the caller rendered it."""
    request = re.findall(r"Request: (.*)\nJSON:(?= |$|<|\n)", text)[-1]
    truth = ANSWERS[request]
    luck = int(hashlib.sha256(request.encode()).hexdigest(), 16) % 100
    allowed = re.search(r"(?:exactly one of|nowhere else): (.*)\.", text)[1].split(", ")
    wrong = luck < 20 or ("Q2" in MODEL and luck < 60) or (body["temperature"] and luck < 50)
    if wrong or truth["intent"] not in allowed:
        truth = {"intent": next(i for i in allowed if i != truth["intent"]), "slots": {}}
    if "[INST]" in text or "--chat-template" in sys.argv:
        return "không phải JSON"
    out = json.dumps(truth, ensure_ascii=False)
    return out[:20] if body["max_tokens"] == 16 else out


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
        if MODEL == os.environ.get("FAKE_BROKEN"):
            os._exit(4)
        timings = {"prompt_ms": 1.5, "predicted_ms": 2.0, "cache_n": 7}
        if self.path == "/completion":
            out = answer(body["prompt"], body)
            return self.reply(200, {"content": out, "stop_type": "eos", "tokens_predicted": 3, "timings": timings})
        content = body["messages"][-1]["content"]
        if "Request: " in content:
            if "Qwen3.5" in MODEL and "response_format" in body:
                return self.reply(400, {"error": "no schema"})
            content = answer("\n".join(m["content"] for m in body["messages"]), body)
            return self.reply(200, {"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                    "usage": {"completion_tokens": 3}, "timings": timings})
        if content == "bad":
            return self.reply(400, {"error": "no schema"})
        if content == "unparsed":
            return self.reply(500, {"error": "The model produced output that does not match the expected x format"})
        if content == "hang":
            time.sleep(60)
        if content == "die":
            os._exit(3)
        self.reply(200, {
            "choices": [{"message": {"content": content.upper()}, "finish_reason": "stop"}],
            "usage": {"completion_tokens": 3},
            "timings": timings,
        })


HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
