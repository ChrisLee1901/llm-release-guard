"""CI checks of the obs profile, standard library only.

python3 scripts/obs_check.py ram          # memory of every running container, and the total
python3 scripts/obs_check.py prometheus   # Prometheus has loaded its targets and alert rules
"""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNITS = {"B": 1 / 1024**2, "KiB": 1 / 1024, "MiB": 1, "GiB": 1024}


def mib(usage):
    """'12.5MiB / 512MiB' of docker stats -> 12.5"""
    number, unit = re.match(r"([\d.]+)\s*([A-Za-z]+)", usage).groups()  # type: ignore[union-attr]
    return float(number) * UNITS[unit]


def problems(targets, rules, root=ROOT):
    """What Prometheus' API answers, against ops/prometheus.yml and ops/alerts.yml."""
    health = {t["labels"]["job"]: t["health"] for t in targets["data"]["activeTargets"]}
    loaded = {r["name"]: r["health"] for g in rules["data"]["groups"] for r in g["rules"]}
    jobs = re.findall(r"job_name: (\S+)", (root / "ops/prometheus.yml").read_text(encoding="utf-8"))
    alerts = re.findall(r"alert: (\S+)", (root / "ops/alerts.yml").read_text(encoding="utf-8"))
    found = [f"target {job} is not loaded" for job in jobs if job not in health]
    if health.get("gateway") != "up":
        found.append(f"the gateway target is {health.get('gateway')}")
    return found + [f"rule {a}: {loaded.get(a, 'not loaded')}" for a in alerts if loaded.get(a) != "ok"]


def main(command):
    if command == "ram":
        args = ["docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}}"]
        out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
        total = 0.0
        for line in out.splitlines():
            name, usage = line.split(" ", 1)
            total += mib(usage)
            print(f"{name}: {mib(usage):.0f} MiB")
        print(f"total: {total:.0f} MiB (stand-in model servers: a real llama-server needs far more)")
        return 0

    def get(path):
        with urllib.request.urlopen("http://127.0.0.1:9090/api/v1/" + path, timeout=30) as reply:
            return json.load(reply)

    targets, rules = get("targets"), get("rules")
    for target in targets["data"]["activeTargets"]:
        print(f"target {target['labels']['job']}: {target['health']}")
    found = problems(targets, rules)
    print("\n".join(found) or "targets and alert rules are loaded")
    return 1 if found else 0


if __name__ == "__main__":
    if sys.argv[1:] not in (["ram"], ["prometheus"]):
        sys.exit("usage: obs_check.py ram|prometheus")
    sys.exit(main(sys.argv[1]))
