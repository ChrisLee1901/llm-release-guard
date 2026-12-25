import json
from pathlib import Path

import pytest

from lrg.core.config import ConfigError, load_contract, load_release, parse_contract, release_id

CONTRACT = """
name = "massive-json"
family = "structured"
margin = 0.05
alpha = 0.05
min_samples = 300
primary = ["intent", "slots_f1"]
slices = ["calendar", "play", "qa", "email", "iot"]

[limits]
latency_p95_ratio = 1.5
tokens_ratio = 1.5

[options]
required = ["intent", "slots"]

[selftest]
known_bad = "releases/massive/bad-half-labels.toml"
"""

RELEASE = """
name = "stable"
contract = "massive-json"
[model]
repo = "unsloth/Qwen3.5-0.8B-GGUF"
file = "Qwen3.5-0.8B-Q8_0.gguf"
sha256 = "abc"
[prompt]
system = "prompts/v1.md"
examples = 8
[sampling]
temperature = 0.0
max_tokens = 256
[server]
ctx = 4096
"""


def change(old, new, text=CONTRACT):
    assert old in text
    return text.replace(old, new)


def test_parse_contract():
    c = parse_contract(CONTRACT)
    assert (c.primary, c.latency_p95_ratio, c.options["required"], c.known_bad) == (
        ("intent", "slots_f1"),
        1.5,
        ["intent", "slots"],
        "releases/massive/bad-half-labels.toml",
    )


def test_defaults(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text('name = "n"\nfamily = "exact"\nprimary = ["match"]\n', encoding="utf-8")
    c = load_contract(path)
    assert (c.margin, c.alpha, c.min_samples, c.slices, c.tokens_ratio, c.options) == (0.05, 0.05, 300, (), None, {})


@pytest.mark.parametrize(
    "old, new, message",
    [
        ('family = "structured"', 'family = "abc"', "family"),
        ('"iot"]', '"iot", "a", "b"]', "tối đa 6"),
        ("margin = 0.05", "margin = 0", "margin"),
        ("margin = 0.05", "margin = 1.2", "margin"),
        ("margin = 0.05", "marign = 0.05", "marign"),
        ("tokens_ratio", "token_ratio", "token_ratio"),
        ("required =", "requird =", "requird"),
        ('primary = ["intent", "slots_f1"]', "primary = []", "primary"),
        ("min_samples = 300", "min_samples = 99", "min_samples"),
        ('name = "massive-json"', "name =", "TOML"),
        ('name = "massive-json"', "name = " + "[" * 5000, "TOML"),
        ("latency_p95_ratio = 1.5", "latency_p95_ratio = inf", "limits"),
    ],
)
def test_bad_contract(old, new, message):
    with pytest.raises(ConfigError, match=message):
        parse_contract(change(old, new))


def test_infinite_tolerance_would_accept_every_number():
    with pytest.raises(ConfigError, match="tolerance"):
        parse_contract('name = "n"\nfamily = "exact"\nprimary = ["match"]\n[options]\ntolerance = inf\n')


def repo(tmp_path, text=RELEASE, prompt="Phân loại câu.\n"):
    (tmp_path / "prompts").mkdir(exist_ok=True)
    (tmp_path / "prompts" / "v1.md").write_bytes(prompt.encode())
    (tmp_path / "r.toml").write_text(text, encoding="utf-8")
    return load_release(tmp_path / "r.toml")


def test_release_id_ignores_key_order_and_line_endings(tmp_path):
    first = release_id(repo(tmp_path), tmp_path)
    moved = change("temperature = 0.0\nmax_tokens = 256", "max_tokens = 256\ntemperature = 0.0", RELEASE)
    assert len(first) == 12 and release_id(repo(tmp_path, moved, "Phân loại câu.\r\n"), tmp_path) == first


def test_release_id_follows_file_content(tmp_path):
    first = release_id(repo(tmp_path), tmp_path)
    assert release_id(repo(tmp_path, prompt="Phân loại câu!\n"), tmp_path) != first


def test_release_id_follows_the_content_of_the_examples_file(tmp_path):
    release = repo(tmp_path, change("examples = 8", 'examples = 8\nexamples_file = "pool.jsonl"', RELEASE))
    ids = []
    for text in ("a\n", "b\n", "b\r\n"):
        (tmp_path / "pool.jsonl").write_bytes(text.encode())
        ids.append(release_id(release, tmp_path))
    assert ids[0] != ids[1] == ids[2] and release_id(repo(tmp_path), tmp_path) not in ids


# every release that existed before prompt.examples_file, as recorded by the runs and ADRs
def test_ids_of_existing_releases_do_not_change():
    root = Path(__file__).parents[2]
    recorded = json.loads((root / "tests/core/release_ids.json").read_text(encoding="utf-8"))
    assert {name: release_id(load_release(root / name), root) for name in recorded} == recorded
    assert len(recorded) == 52


@pytest.mark.parametrize("path", ["../../etc/x", "prompts/missing.md"])
def test_release_path_must_be_a_file_inside_the_repo(tmp_path, path):
    with pytest.raises(ConfigError):
        release_id(repo(tmp_path, change("prompts/v1.md", path, RELEASE)), tmp_path)


def test_release_unknown_key(tmp_path):
    with pytest.raises(ConfigError, match="smapling"):
        repo(tmp_path, change("[sampling]", "[smapling]", RELEASE))
