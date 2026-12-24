"""Build kaggle/phase0.ipynb from kaggle/src and kaggle/data. Run: python kaggle/build_notebooks.py"""

import base64
import bz2
import hashlib
import json
from pathlib import Path

KAGGLE = Path(__file__).resolve().parent
LIMIT = 1_000_000  # Kaggle refuses a notebook source above 1 MB


def text(path):
    return path.read_text(encoding="utf-8")  # universal newlines: same result with autocrlf


def build():
    sources = {p.name: text(p) for p in sorted((KAGGLE / "src").glob("*.py"))}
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
    notebook = {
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
    out = json.dumps(notebook, ensure_ascii=False, indent=1) + "\n"
    if len(out.encode()) > LIMIT:
        raise SystemExit(f"notebook is {len(out.encode())} bytes, limit {LIMIT}")
    return out


if __name__ == "__main__":
    (KAGGLE / "phase0.ipynb").write_text(build(), encoding="utf-8", newline="\n")
