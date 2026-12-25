"""Rules for a public repo: pinned actions, free runners, least privilege, no text from a PR in a script."""

import re
from pathlib import Path

import pytest
import yaml

GITHUB = Path(__file__).parents[1] / ".github"
WORKFLOWS = {p.name: yaml.safe_load(p.read_text(encoding="utf-8")) for p in (GITHUB / "workflows").glob("*.y*ml")}
JOBS = {(name, job): spec for name, w in WORKFLOWS.items() for job, spec in w["jobs"].items()}
STEPS = [(f"{name}/{job}", s) for (name, job), spec in JOBS.items() for s in spec.get("steps", [])]

FREE = {"ubuntu-latest"}
READ = {"contents": "read"}
# every job that may do more than read; a new entry needs a reason
MAY_WRITE = {
    ("codeql.yml", "analyze"): {"contents": "read", "security-events": "write"},
    ("release.yml", "publish"): {"contents": "write"},
    ("release.yml", "image-publish"): {"packages": "write"},  # pushes the image built without that right
    ("pages.yml", "deploy"): {"pages": "write", "id-token": "write"},
}


def test_there_is_something_to_check():
    assert {"ci.yml", "model-gate.yml", "codeql.yml", "release.yml"} <= WORKFLOWS.keys()
    assert len(STEPS) > 20


@pytest.mark.parametrize("name", WORKFLOWS)
def test_triggers_and_default_permissions(name):
    on = WORKFLOWS[name][True]  # YAML 1.1 reads the key `on` as true
    # these two run with secrets and a write token on content from a fork
    assert not {"pull_request_target", "workflow_run"} & set(on)
    assert WORKFLOWS[name]["permissions"] == READ


@pytest.mark.parametrize("key", JOBS, ids="/".join)
def test_jobs(key):
    job = JOBS[key]
    assert job.get("permissions", READ) == MAY_WRITE.get(key, READ)
    if "uses" in job:
        assert job["uses"].startswith("./.github/workflows/")
        return
    assert job["runs-on"] in FREE  # larger runners cost money
    assert job["timeout-minutes"] <= 60


def test_steps():
    for where, step in STEPS:
        # an expression in a script is pasted before the shell reads it: pass values through env
        assert "${{" not in step.get("run", ""), where
        if not (uses := step.get("uses")):
            continue
        assert re.fullmatch(r"[\w.-]+(/[\w.-]+)+@[0-9a-f]{40}", uses), (where, uses)
        options = step.get("with", {})
        if uses.startswith("actions/checkout@"):
            assert options["persist-credentials"] is False, where
        if uses.startswith("actions/upload-artifact@"):
            assert options["retention-days"] == 3, where


def test_required_checks_always_report():
    for name, job in (("ci.yml", "ci-ok"), ("model-gate.yml", "model-ok")):
        on = WORKFLOWS[name][True]["pull_request"] or {}
        assert not {"paths", "paths-ignore", "branches", "branches-ignore"} & set(on)
        spec = JOBS[name, job]
        assert spec["if"] == "always()"
        assert set(spec["needs"]) == {j for n, j in JOBS if n == name} - {job}
    assert "edited" in WORKFLOWS["model-gate.yml"][True]["pull_request"]["types"]


def test_dependabot_is_weekly():
    updates = yaml.safe_load((GITHUB / "dependabot.yml").read_text(encoding="utf-8"))["updates"]
    assert {"uv", "github-actions"} <= {u["package-ecosystem"] for u in updates}
    assert {u["schedule"]["interval"] for u in updates} == {"weekly"}


def test_the_web_is_scanned_as_soon_as_it_exists():
    """CodeQL fails on a language without sources, so JavaScript has to arrive together with web/package.json."""
    web = (GITHUB.parent / "web/package.json").exists()
    assert ("javascript-typescript" in JOBS["codeql.yml", "analyze"]["strategy"]["matrix"]["language"]) == web
    updates = yaml.safe_load((GITHUB / "dependabot.yml").read_text(encoding="utf-8"))["updates"]
    assert ("npm" in {u["package-ecosystem"] for u in updates}) == web
