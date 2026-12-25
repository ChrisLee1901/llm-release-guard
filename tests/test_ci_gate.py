"""The model gate of a PR: the decision table, and the shell steps of model-gate.yml against a real git repo."""

import os
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import ci_gate
import pytest
import yaml
from llama import FakeLlama

from lrg.core.config import load_contract, load_release
from lrg.run.runner import load_split, run_split

ROOT = Path(__file__).parents[1]
CONTRACT = ROOT / ci_gate.CONTRACT
# not releases/ci/stable.toml: a PR that breaks that one must be stopped by the model gate, not by these tests
REAL = ROOT / "releases/massive-json/stable.toml"
ITEMS = load_split("smoke", ROOT)
IDS = [i["id"] for i in ITEMS]
JOBS = yaml.safe_load((ROOT / ".github/workflows/model-gate.yml").read_text(encoding="utf-8"))["jobs"]
SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="no POSIX shell")


def verdict(decision, *reasons, stable=0.8):
    return {"decision": decision, "reasons": list(reasons), "metrics": [{"name": "intent", "stable": stable}]}


@pytest.mark.parametrize(
    "code, result, ok",
    [
        (0, verdict("PROMOTE", "not_worse"), True),
        (1, verdict("ROLLBACK", "worse:intent"), False),
        (2, verdict("HOLD", "inconclusive:intent"), True),
        (2, verdict("PAUSE", "infra_unhealthy"), False),
        (3, None, False),
        # a HOLD that is not about a small sample means nothing was checked
        (2, verdict("HOLD", "inconclusive:intent", stable=0.1), False),
        (2, verdict("HOLD", "too_few_samples"), False),
        (2, verdict("HOLD", "inconclusive:intent", "no_tokens_data"), False),
        (2, verdict("HOLD"), False),
        # the exit code and the file must agree
        (0, None, False),
        (0, {}, False),
        (0, verdict("ROLLBACK", "worse:intent"), False),
        (2, verdict("PROMOTE", "not_worse"), False),
        (1, verdict("PROMOTE", "not_worse"), False),
        (0, verdict("SHIP_IT"), False),
        (-9, None, False),
    ],
)
def test_decision_table(code, result, ok):
    passed, message = ci_gate.conclude(code, result, 0.10)
    assert passed is ok
    assert message.startswith("XANH" if ok else "ĐỎ")


def test_contract_and_release():
    contract = load_contract(CONTRACT)
    assert (contract.min_samples, contract.margin, contract.primary) == (100, 0.10, ("intent",))
    assert contract.latency_p95_ratio is None and contract.slices == ()
    assert ci_gate.unwatched(ROOT) == []


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    """Result files of the real runner against the fake server: name -> path."""
    folder = tmp_path_factory.mktemp("out")
    release = load_release(REAL)
    release = replace(release, prompt={**release.prompt, "examples": 0})  # fast prompts
    half = load_release(ROOT / "releases/massive-json/bad-half-labels.toml").prompt
    runs = {
        "stable": (release, {}),
        "half": (replace(release, prompt=half), {}),
        "noisy": (release, dict.fromkeys(IDS[9:14], "wrong")),
        "small-drop": (replace(release, name="x"), dict.fromkeys(IDS[:9], "wrong")),
        "errors": (release, dict.fromkeys(IDS[:5], "400")),
        "garbage": (release, dict.fromkeys(IDS, "wrong")),
    }
    for name, (r, behaviour) in runs.items():
        with FakeLlama(ITEMS, behaviour) as fake:
            run_split(r, ITEMS, fake.url, folder / f"{name}.jsonl", root=ROOT)
    return folder


@pytest.mark.parametrize(
    "stable, candidate, ok, text",
    [
        ("stable", "stable", True, "Bản phát hành CI không đổi"),
        ("noisy", "small-drop", True, "HOLD"),
        ("stable", "half", False, "worse:intent"),
        ("errors", "stable", False, "PAUSE"),
        ("garbage", "garbage", False, "inconclusive:intent"),
        ("stable", "missing", False, "mã thoát 3"),
    ],
)
def test_report(results, monkeypatch, stable, candidate, ok, text):
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(ci_gate, "not_run", lambda pr: 0)
    passed, report = ci_gate.check(results / f"{stable}.jsonl", results / f"{candidate}.jsonl", ROOT, False)
    assert passed is ok, report
    assert text in report and ci_gate.LIMIT in report
    assert ("CẢNH BÁO" in report) == (candidate == "small-drop")


def git(repo, *args):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args]
    return subprocess.run(command, cwd=repo, check=True, capture_output=True, encoding="utf-8").stdout


def write(repo, files):
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")


CI_RELEASE = REAL.read_text(encoding="utf-8")


@pytest.fixture
def merge(tmp_path):
    """A checkout like the one of a pull_request run: HEAD merges the PR, HEAD^1 is the base."""

    def make(changes, base=None):
        repo = tmp_path / "pr"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        write(
            repo, {ci_gate.RELEASE: CI_RELEASE, "prompts/a.md": "a\n" * 30, "docs/x.md": "x"} if base is None else base
        )
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "base")
        git(repo, "switch", "-qc", "pr")
        changes(repo)
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "pr")
        git(repo, "switch", "-q", "main")
        git(repo, "merge", "-q", "--no-ff", "-m", "merge", "pr")
        return repo

    return make


def step(job, name):
    return next(s["run"] for s in JOBS[job]["steps"] if name in (s.get("id"), s.get("name")))


def shell(script, cwd, tmp_path, **env):
    assert SH
    output = tmp_path / "output"
    output.touch()
    done = subprocess.run(
        [SH, "-e", "-c", script],
        cwd=cwd,
        env={**os.environ, "GITHUB_OUTPUT": output.as_posix(), **env},
        capture_output=True,
    )
    return done.returncode, output.read_text(encoding="utf-8")


@needs_sh
@pytest.mark.parametrize(
    "path, needed",
    [
        ("docs/x.md", "false"),
        ("web/src/app.ts", "false"),
        ("tests/test_x.py", "false"),
        ("prompts/massive-json/v1.md", "true"),
        ("releases/ci/stable.toml", "true"),
        ("contracts/schemas/massive.json", "true"),
        ("src/lrg/run/client.py", "true"),
        ("data/splits/examples.jsonl", "true"),
        ("scripts/ci_gate.py", "true"),
        (".github/workflows/model-gate.yml", "true"),
        ("uv.lock", "true"),
        ("prompts/x $(touch owned).md", "true"),
    ],
)
def test_changes_that_need_the_model(merge, tmp_path, path, needed):
    repo = merge(lambda r: write(r, {path: "changed"}))
    assert shell(step("changes", "diff"), repo, tmp_path) == (0, f"needed={needed}\n")
    assert not (repo / "owned").exists()


@needs_sh
def test_moving_a_prompt_away_needs_the_model(merge, tmp_path):
    repo = merge(lambda r: (r / "prompts/a.md").rename(r / "docs/a.md"))
    assert shell(step("changes", "diff"), repo, tmp_path) == (0, "needed=true\n")


@needs_sh
def test_changes_fails_without_a_base(tmp_path):
    repo = tmp_path / "pr"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "commit", "-q", "--allow-empty", "-m", "only")
    for job, name in (("changes", "diff"), ("gate", "tree")):
        code, output = shell(step(job, name), repo, tmp_path)
        assert code != 0 and output == ""


@needs_sh
def test_the_gate_uses_the_base_branch(merge, tmp_path):
    changed = {ci_gate.RELEASE: CI_RELEASE.replace("v1.md", "v2.md"), "contracts/ci-massive.toml": "margin = 0.99"}
    repo = merge(lambda r: write(r, changed))
    assert shell(step("gate", "tree"), repo, tmp_path) == (0, "bootstrap=\n")
    assert "v1.md" in (tmp_path / "base" / ci_gate.RELEASE).read_text(encoding="utf-8")
    assert not (tmp_path / "base/contracts/ci-massive.toml").exists()


@needs_sh
def test_only_the_first_pr_is_compared_with_itself(merge, tmp_path):
    repo = merge(lambda r: write(r, {ci_gate.RELEASE: CI_RELEASE}), base={"README.md": "x"})
    assert shell(step("gate", "tree"), repo, tmp_path) == (0, "bootstrap=--bootstrap\n")
    assert (tmp_path / "base" / ci_gate.RELEASE).exists()


@needs_sh
def test_the_cache_key_is_the_hash_of_the_model(tmp_path):
    sha, other = load_release(REAL).model["sha256"], "0" * 64
    write(tmp_path, {f"base/{ci_gate.RELEASE}": CI_RELEASE, f"pr/{ci_gate.RELEASE}": CI_RELEASE.replace(sha, other)})
    assert shell(step("gate", "model"), tmp_path, tmp_path) == (0, f"base={sha}\npr={other}\n")


@pytest.mark.parametrize("side", ["base", "pr"])
def test_each_side_has_its_own_model_folder(side):
    """Two revisions of a model can share a file name."""
    folder = "${{ github.workspace }}/models/${{ steps.model.outputs.SIDE }}".replace("SIDE", side)
    names = {"base": "Run the base release", "pr": "Run the PR release"}
    steps = [
        s
        for s in JOBS["gate"]["steps"]
        if s.get("name") in (names[side], f"Fetch the {'PR' if side == 'pr' else side} model (SHA-256 checked)")
    ]
    assert [s["env"]["LRG_MODELS"] for s in steps] == [folder, folder]


@needs_sh
def test_a_release_tag_must_be_on_main(merge, tmp_path):
    workflow = yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8"))
    checkout, check = workflow["jobs"]["build"]["steps"][:2]
    assert checkout["with"]["fetch-depth"] == 0
    repo = merge(lambda r: write(r, {"docs/x.md": "changed"}))
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert shell(check["run"], repo, tmp_path)[0] == 0
    git(repo, "commit", "-q", "--allow-empty", "-m", "not on main")
    assert shell(check["run"], repo, tmp_path)[0] != 0


@needs_sh
@pytest.mark.parametrize("changes", ["success", "failure", "cancelled", "skipped"])
@pytest.mark.parametrize("needed", ["true", "false", ""])
@pytest.mark.parametrize("gate", ["success", "failure", "cancelled", "skipped"])
def test_model_ok(tmp_path, changes, needed, gate):
    job = JOBS["model-ok"]
    assert job["if"] == "always()" and set(job["needs"]) == {"changes", "gate"}
    code, _ = shell(job["steps"][0]["run"], tmp_path, tmp_path, STATE=f"{changes}/{needed}/{gate}")
    green = {("success", "true", "success"), ("success", "false", "skipped")}
    assert (code == 0) == ((changes, needed, gate) in green)


def test_changes_the_gate_did_not_run_are_counted(merge):
    files = {
        ci_gate.RELEASE: CI_RELEASE.replace("temperature = 0", "temperature = 0 "),
        "prompts/massive-json/v1.md": "used",
        "releases/qa-short/stable.toml": "not used",
        "contracts/ci-massive.toml": "not used: the base contract is",
        "docs/x.md": "not a release",
    }
    assert ci_gate.not_run(merge(lambda r: write(r, files))) == 2


def test_a_release_may_not_read_files_that_are_not_watched(tmp_path):
    write(tmp_path, {ci_gate.RELEASE: CI_RELEASE.replace("prompts/massive-json/v1.md", "prompts/../docs/x.md")})
    assert ci_gate.unwatched(tmp_path) == ["prompts/../docs/x.md"]
    own = CI_RELEASE.replace("examples = 8", 'examples = 8\nexamples_file = "docs/pool.jsonl"')
    write(tmp_path, {ci_gate.RELEASE: own})
    assert ci_gate.unwatched(tmp_path) == ["docs/pool.jsonl"]
