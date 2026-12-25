"""Build every kaggle/*.ipynb from the sources. Run: python kaggle/build_notebooks.py"""

import base64
import bz2
import hashlib
import json
from pathlib import Path

KAGGLE = Path(__file__).resolve().parent
PHASE0 = ("data", "experiment", "phase0", "score", "session")
# what run.ipynb needs from the repo; it builds data/splits itself
RUN = ("src/lrg/**/*.py", "contracts/*.toml", "contracts/schemas/*.json", "releases/*/*.toml", "prompts/*/*.md", "data/splits/README.md",
       "scripts/build_data.py", "scripts/fetch_model.py", "kaggle/jobs.json", "kaggle/phase0_smoke.json",
       "kaggle/src/data.py", "kaggle/src/phase0.py", "kaggle/src/run.py", "kaggle/src/session.py")
PR_GATE = ("contracts/ci-", "releases/ci/")  # only GitHub Actions runs these
LIMIT = 1_000_000  # Kaggle refuses a notebook source above 1 MB


def text(path):
    return path.read_text(encoding="utf-8")  # universal newlines: same result with autocrlf


def build():
    sources = {f"{name}.py": text(KAGGLE / "src" / f"{name}.py") for name in PHASE0}
    data = {p.name: text(p) for p in sorted((KAGGLE / "data").glob("*.jsonl"))}
    version = hashlib.sha256(json.dumps([sources, data]).encode()).hexdigest()[:12]
    blobs = {k: base64.b64encode(bz2.compress(v.encode())).decode() for k, v in data.items()}
    cells = [
        "import os\nos.makedirs('/kaggle/temp/lrg/src')\nos.makedirs('/kaggle/temp/lrg/data')",
        *(f"%%writefile /kaggle/temp/lrg/src/{name}\n{source}" for name, source in sources.items()),
        "import sys\nfrom pathlib import Path\n\nsys.path.insert(0, '/kaggle/temp/lrg/src')\nimport experiment\nimport phase0\n\n"
        "command = phase0.install(Path('/kaggle/temp'))\ndevices = phase0.check_gpus(command)",
        f"import base64, bz2\n\nfor name, blob in {json.dumps(blobs)}.items():\n"
        "    Path('/kaggle/temp/lrg/data', name).write_bytes(bz2.decompress(base64.b64decode(blob)))",
        f"env = phase0.environment(devices, {version!r})\n"
        "phase0.main(command, env, previous=phase0.previous_output(), pipeline=experiment.pipeline)",
        "print(phase0.message())",
    ]
    return notebook(cells, version)


def build_run(module="run", extra=(), setup=(), start=None):
    start = start or (
        "env = phase0.environment(devices, VERSION)\n"
        f"phase0.main(command, env, previous=phase0.previous_output(), pipeline={module}.pipeline)")
    root = KAGGLE.parent
    files = {p.relative_to(root).as_posix(): text(p) for pattern in (*RUN, *extra) for p in sorted(root.glob(pattern))}
    files = {name: source for name, source in files.items() if not name.startswith(PR_GATE)}
    source = json.dumps(files, ensure_ascii=False, sort_keys=True)
    version = hashlib.sha256(source.encode()).hexdigest()[:12]
    blob = base64.b64encode(bz2.compress(source.encode())).decode()
    return notebook([
        "import base64, bz2, json, sys\nfrom pathlib import Path\n\nroot = Path('/kaggle/temp/lrg')\n"
        f"for name, source in json.loads(bz2.decompress(base64.b64decode({blob!r}))).items():\n"
        "    path = root / name\n    path.parent.mkdir(parents=True, exist_ok=True)\n"
        "    path.write_bytes(source.encode())\n"
        "sys.path[:0] = [str(root / p) for p in ('src', 'kaggle/src', 'scripts')]",
        *setup,
        f"import phase0\nimport {module}\n\n"
        "command = phase0.install(Path('/kaggle/temp'))\ndevices = phase0.check_gpus(command)",
        start.replace("VERSION", repr(version)),
        "print(phase0.message())",
    ], version)


def gateway_packages():
    # the gateway's packages: Kaggle's image has most of them; versions as in uv.lock
    install = (
        "import importlib.util, subprocess\n\n"
        "wanted = {'fastapi': 'fastapi==0.168.4', 'uvicorn': 'uvicorn==0.58.0',\n"
        "          'prometheus_client': 'prometheus-client==0.27.0'}\n"
        "missing = [spec for name, spec in wanted.items() if not importlib.util.find_spec(name)]\n"
        "if missing:\n    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', *missing], check=True)"
    )
    return install


def build_canary():
    return build_run("canary", extra=("kaggle/src/canary.py",), setup=(gateway_packages(),))


def build_drill():
    extra = ("kaggle/src/canary.py", "kaggle/src/drills.py", "scripts/demo.py", "scripts/drill.py",
             "scripts/drill_controller.py", "scripts/slow.py", "ops/drill/stable-rerun.toml")
    return build_run("drills", extra=extra, setup=(gateway_packages(),))


def build_experiment():
    # with __init__.py and first on the path, no installed package named experiments can take its place
    extra = ("experiments/__init__.py", *(f"experiments/gate/{name}" for name in (
        "__init__.py", "run.py", "build_examples.py", "jobs.json", "releases/*.toml")))
    # scripts/kaggle_run.py fills this cell in when it pushes: the tag cannot be known in the commit it points to
    settings = 'PROTOCOL, PILOT, QUOTA_H = "", False, 0.0'
    check = ("import re\n\nif not re.fullmatch('[0-9a-f]{40}', PROTOCOL):\n"
             "    raise RuntimeError('no commit of the tag protocol-v1: push this notebook with scripts/kaggle_run.py')\n"
             "sys.path.insert(0, str(root))")
    return build_run("experiments.gate.run", extra=extra, setup=(settings, check, gateway_packages()),
                     start="experiments.gate.run.main(command, devices, VERSION, PROTOCOL, PILOT, QUOTA_H)")


def notebook(cells, version):
    content = {
        "cells": [
            {"cell_type": "code", "execution_count": None, "id": f"c{i}", "metadata": {}, "outputs": [], "source": c}
            for i, c in enumerate(cells)
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "lrg_build": version,  # scripts/kaggle_run.py compares it with progress.json
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    out = json.dumps(content, ensure_ascii=False, indent=1) + "\n"
    if len(out.encode()) > LIMIT:
        raise SystemExit(f"notebook is {len(out.encode())} bytes, limit {LIMIT}")
    return out


if __name__ == "__main__":
    for name, source in (("phase0", build()), ("run", build_run()), ("canary", build_canary()),
                         ("drill", build_drill()), ("experiment", build_experiment())):
        (KAGGLE / f"{name}.ipynb").write_text(source, encoding="utf-8", newline="\n")
