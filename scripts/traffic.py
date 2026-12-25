"""Simulated traffic for the gateway, standard library only: python scripts/traffic.py --rate 0.1

The questions are rows of data/splits/offline.jsonl and the users are made up.
"""

import argparse
import http.client
import itertools
import json
import time
import urllib.request
from pathlib import Path

SPLIT = Path(__file__).resolve().parents[1] / "data" / "splits" / "offline.jsonl"
TIMEOUT = 60  # the gateway may try the canary and then stable, 30 s each


def send(url, inputs, rate, total=None, sleep=time.sleep, clock=time.monotonic):
    """At most `rate` requests per second, one at a time: a slow server slows the traffic, nothing queues up."""
    sent = failed = 0
    every = max(1, round(rate * 30))  # a line about twice a minute
    for text in itertools.islice(itertools.cycle(inputs), total):
        start = clock()
        body = json.dumps({"messages": [{"role": "user", "content": text}]}).encode()
        headers = {"Content-Type": "application/json", "X-User-Id": f"simulated-{sent}"}
        request = urllib.request.Request(url + "/v1/chat/completions", body, headers)
        sent += 1
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
                reply.read()
        except (OSError, http.client.HTTPException):
            failed += 1
        if sent % every == 0:
            print(f"traffic mô phỏng: đã gửi {sent}, lỗi {failed}", flush=True)
        sleep(max(0.0, 1 / rate - (clock() - start)))
    return sent, failed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Send simulated traffic to the gateway.")
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--rate", type=float, default=0.1, help="requests per second")
    args = parser.parse_args(argv)
    if not args.rate > 0:
        parser.error("--rate must be above 0")
    lines = SPLIT.read_text(encoding="utf-8").splitlines()
    print(f"traffic mô phỏng: {args.rate:g} request/s tới {args.url}", flush=True)
    send(args.url, [json.loads(line)["input"] for line in lines if line], args.rate)


if __name__ == "__main__":
    main()
