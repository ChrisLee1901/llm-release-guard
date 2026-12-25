"""Download the model of a release: uv run python scripts/fetch_model.py releases/massive-json/stable.toml

For compose.yml: fetch_model.py --compose DIR STABLE.toml CANARY.toml
"""

import sys
import time
import urllib.request
from pathlib import Path

from lrg.core.config import load_release
from lrg.run.server import MODELS, model_path, server_args, verified


def url(model):
    return f"https://huggingface.co/{model['repo']}/resolve/{model.get('revision', 'main')}/{model['file']}"


def fetch(model, models, tries=3):
    """The file gets its name only after its hash matches."""
    path = model_path(model, models)
    if path.exists():
        return verified(model, path)
    models.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    try:
        for attempt in range(tries):
            try:
                with urllib.request.urlopen(url(model), timeout=60) as r, part.open("wb") as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                verified(model, part)
                break
            except (OSError, ValueError):  # ModelError: a cut download has the wrong hash
                if attempt == tries - 1:
                    raise
                time.sleep(5 * (attempt + 1))
        return part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def for_compose(models, stable, canary):
    """Both files, and stable.args / canary.args: what each llama-server container is started with."""
    for side, name in (("stable", stable), ("canary", canary)):
        release = load_release(Path(name))
        args = server_args(release, fetch(release.model, models), 8080)
        args[args.index("--host") + 1] = "0.0.0.0"  # reachable by the other containers, the port is not published
        args.append("--metrics")  # for Prometheus; only where serving, so that measured runs stay as they were
        (models / f"{side}.args").write_bytes(b"".join(a.encode() + b"\0" for a in args))
        print(f"{side}: {name} -> {release.model['file']}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--compose"]:
        for_compose(Path(sys.argv[2]), *sys.argv[3:])
    else:
        for name in sys.argv[1:]:
            print(fetch(load_release(Path(name)).model, MODELS))
