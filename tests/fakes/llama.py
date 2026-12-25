"""Stands in for llama-server: the OpenAI chat protocol with `timings`, and behaviour chosen per row id.

In a test: `with FakeLlama(items, {"7": "wrong"}) as fake`. As a program it takes llama-server's arguments, answers
from data/splits, and damages answers the way the real change would. Its results are for tests only.
"""

import hashlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SPLITS = Path(__file__).resolve().parents[2] / "data" / "splits"


def find(items, content):
    """The row whose input ends last in the prompt: examples and passages come before the question."""
    placed = [(content.rfind(i["input"]) + len(i["input"]), len(i["input"]), n) for n, i in enumerate(items)]
    # a question of nobody's (the rollback check of the controller) gets the first row's answer
    return items[max((p for p in placed if items[p[2]]["input"] in content), default=(0, 0, 0))[2]]


def answer(item, body, wrong):
    """The message a model would return for this request."""
    expected = item["expected"]
    if tools := body.get("tools"):
        calls = []
        for want in expected if isinstance(expected, list) else [expected]:
            arguments = {} if wrong else {k: v[0] for k, v in want["arguments"].items() if v[0] != ""}
            # the name as sent, which may carry a prefix
            sent = next(t["function"]["name"] for t in tools if t["function"]["name"].endswith(want["name"]))
            function = {"name": sent, "arguments": json.dumps(arguments, ensure_ascii=False)}
            calls.append({"id": "x", "type": "function", "function": function})
        return {"content": None, "tool_calls": calls}
    if body.get("response_format"):
        schema = body["response_format"]["json_schema"]["schema"]
        labels = schema["enum"] if "enum" in schema else schema["properties"]["intent"]["enum"]
        intent, slots = expected["intent"], expected["slots"]
        if wrong or intent not in labels:
            intent, slots = next(x for x in labels if x != intent), {}
        return {"content": json.dumps(intent if "enum" in schema else {"intent": intent, "slots": slots})}
    text = expected[0] if isinstance(expected, list) else expected
    return {"content": "sai hoàn toàn" if wrong else text}


class FakeLlama:
    def __init__(self, items, behaviour=None, port=0, damage=lambda item, body: False, host="127.0.0.1", ms=None):
        self.items, self.behaviour, self.damage = items, behaviour or {}, damage
        self.calls = []  # row ids, in order
        self.bodies = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # type: ignore[override]
                pass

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
                if content.startswith("một hai ba một hai ba"):  # the kernel warm-up
                    return self.reply(200, {})
                if ms:  # really waited and reported as such, for the drills
                    time.sleep(ms / 1000)
                item = find(fake.items, content)
                fake.calls.append(item["id"])
                fake.bodies.append(body)
                how = fake.behaviour.get(item["id"])
                if how == "close":
                    self.close_connection = True
                    return self.connection.close()
                if how == "hang":
                    time.sleep(1)
                if how == "500":
                    return self.reply(500, {"error": "boom"})
                if how == "400":
                    return self.reply(400, {"error": "bad schema"})
                if how == "unparsed":
                    return self.reply(500, {"error": "The model produced output that does not match the expected x"})
                message = answer(item, body, how == "wrong" or fake.damage(item, body))
                if how in ("garbage", "off_schema"):
                    message = {"content": "not json at all" if how == "garbage" else '{"intent": "nope", "slots": {}}'}
                finish = "stop"
                took = (0.0, ms) if ms else (50.0, 5000.0 if how == "slow" else 100.0)
                if body.get("max_tokens", 256) <= 16 and message["content"]:
                    message["content"], finish = message["content"][:40], "length"
                timings = {"prompt_ms": took[0], "predicted_ms": took[1], "cache_n": 7}
                reply = {"choices": [{"message": message, "finish_reason": finish}], "usage": {"completion_tokens": 9}}
                self.reply(200, reply if how == "no_timings" else {**reply, "timings": timings})

        self.http = ThreadingHTTPServer((host, port), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"

    def __enter__(self):
        threading.Thread(target=self.http.serve_forever, args=(0.01,), daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.http.shutdown()
        self.http.server_close()


def main():
    if "--list-devices" in sys.argv:
        return print("Available devices:\n  CUDA0: fake\n  CUDA1: fake")
    model = Path(sys.argv[sys.argv.index("-m") + 1]).name
    share = 60 if "Q2" in model else 35 if "--chat-template" in sys.argv else 20

    def damage(item, body):
        luck = int(hashlib.sha256(item["input"].encode()).hexdigest(), 16) % 100
        return luck < share or item.get("context", "") not in body["messages"][-1]["content"]

    names = ("smoke", "offline", "xquad", "bfcl", "wikilingua", "probe1", "probe2", "probe3")
    names += ("xquad600", "bfcl300", "wikilingua300")
    files = [SPLITS / f"{n}.jsonl" for n in names]
    items = [json.loads(x) for f in files if f.exists() for x in f.read_text(encoding="utf-8").splitlines()]
    port, host = (sys.argv[sys.argv.index(flag) + 1] for flag in ("--port", "--host"))
    ms = float(sys.argv[sys.argv.index("--ms") + 1]) if "--ms" in sys.argv else None
    FakeLlama(items, port=int(port), damage=damage, host=host, ms=ms).http.serve_forever()


if __name__ == "__main__":
    main()
