"""Contracts and releases, read from TOML."""

import hashlib
import json
import math
import re
import tomllib
from dataclasses import asdict
from pathlib import Path
from typing import Any

from lrg.core.types import Contract, Release

# family -> allowed [options] keys. A typo must not silently switch a check off.
OPTIONS = {
    "exact": {"number_format", "tolerance", "pattern", "unit"},
    "structured": {"mode", "required", "fields", "unordered", "normalize"},
    "short_text": set(),
    "free_text": {"language", "check_numbers", "required_terms", "banned_phrases"},
    "custom": {"function"},
}
# Release keys that name a file in the repo; the file content goes into release_id.
PATHS = (("prompt", "system"), ("prompt", "schema"), ("prompt", "examples_file"))
TABLES = ("model", "prompt", "sampling", "server")


class ConfigError(ValueError):
    pass


def _toml(text):
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as e:
        raise ConfigError(f"TOML hỏng: {e}") from e


def _keys(table, allowed, where):
    if not isinstance(table, dict):
        raise ConfigError(f"{where} phải là một bảng")
    if unknown := sorted(set(table) - set(allowed)):
        raise ConfigError(f"khoá lạ trong {where}: {', '.join(unknown)}")
    return table


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < math.inf


def _strings(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _check(ok, message):
    if not ok:
        raise ConfigError(message)


def _check_options(o):
    _check(o.get("number_format", "vi") in ("vi", "en"), 'number_format phải là "vi" hoặc "en"')
    tolerance = o.get("tolerance", 0)
    _check(_number(tolerance) and tolerance >= 0, "tolerance phải là số không âm")
    if "pattern" in o:
        try:
            re.compile(o["pattern"])
        except (re.error, TypeError) as e:
            raise ConfigError(f"pattern hỏng: {e}") from e
    _check(o.get("mode", "json") in ("json", "tool_call"), 'mode phải là "json" hoặc "tool_call"')
    _check(_strings(o.get("required", [])), "required phải là danh sách chuỗi")
    _check(o.get("language", "vi") == "vi", 'language hiện chỉ có "vi"')
    _check(isinstance(o.get("check_numbers", False), bool), "check_numbers phải là true hoặc false")
    _check(o.get("unit", "vnd") in ("percent", "vnd"), 'unit phải là "percent" hoặc "vnd"')
    _check(isinstance(o.get("unordered", False), bool), "unordered phải là true hoặc false")
    kinds = o.get("normalize", [])
    _check(_strings(kinds) and set(kinds) <= {"date", "time"}, 'normalize là danh sách gồm "date", "time"')
    fields = o.get("fields", [])
    _check(_strings(fields) and all("." in f for f in fields), 'fields là danh sách đường dẫn dạng "address.city"')
    _check(not (fields and o.get("mode") == "tool_call"), 'fields không dùng được với mode = "tool_call"')
    for key in ("required_terms", "banned_phrases"):
        terms = o.get(key, [])
        _check(_strings(terms) and all(t.strip() for t in terms), f"{key} phải là danh sách chuỗi không rỗng")


def parse_contract(text: str) -> Contract:
    top = {"name", "family", "margin", "alpha", "min_samples", "primary", "slices", "limits", "options", "selftest"}
    d: Any = _keys(_toml(text), top, "contract")
    name, family, primary = d.get("name"), d.get("family"), d.get("primary")
    _check(isinstance(name, str) and name != "", "thiếu name")
    _check(isinstance(family, str) and family in OPTIONS, f"family phải là một trong: {', '.join(OPTIONS)}")
    _check(_strings(primary) and primary, "primary phải là danh sách tên chỉ số, không rỗng")
    margin, alpha, min_samples = d.get("margin", 0.05), d.get("alpha", 0.05), d.get("min_samples", 300)
    _check(_number(margin) and 0 < margin < 1, "margin phải nằm trong (0, 1)")
    _check(_number(alpha) and 0 < alpha < 0.5, "alpha phải nằm trong (0, 0.5)")
    # the interval in stats.py is a normal approximation
    _check(_number(min_samples) and isinstance(min_samples, int) and min_samples >= 100, "min_samples phải >= 100")
    slices = d.get("slices", [])
    _check(_strings(slices), "slices phải là danh sách chuỗi")
    _check(len(slices) <= 6, "slices: tối đa 6 lát cắt")
    limits = _keys(d.get("limits", {}), ("latency_p95_ratio", "tokens_ratio"), "limits")
    _check(all(_number(v) and v > 0 for v in limits.values()), "limits phải là số dương")
    options = _keys(d.get("options", {}), OPTIONS[family], f"options ({family})")
    _check_options(options)
    if family == "custom":
        function = options.get("function")
        _check(isinstance(function, str) and ".py:" in function, 'custom cần options.function = "file.py:hàm"')
    known_bad = _keys(d.get("selftest", {}), ("known_bad",), "selftest").get("known_bad")
    _check(known_bad is None or isinstance(known_bad, str), "known_bad phải là đường dẫn")
    return Contract(
        name,
        family,
        margin,
        alpha,
        min_samples,
        tuple(primary),
        tuple(slices),
        limits.get("latency_p95_ratio"),
        limits.get("tokens_ratio"),
        options,
        known_bad,
    )


def load_contract(path: Path) -> Contract:
    return parse_contract(path.read_text(encoding="utf-8-sig"))


def load_release(path: Path) -> Release:
    d = _keys(_toml(path.read_text(encoding="utf-8-sig")), ("name", "contract", *TABLES), "release")
    _check(all(isinstance(d.get(k), str) for k in ("name", "contract")), "release thiếu name hoặc contract")
    _check(all(isinstance(d.get(k), dict) for k in TABLES), f"release cần đủ các bảng: {', '.join(TABLES)}")
    return Release(d["name"], d["contract"], *(d[k] for k in TABLES))


def release_id(r: Release, root: Path) -> str:
    """12 hex digits over the whole release, with file paths replaced by the hash of the file content."""
    data = asdict(r)
    root = root.resolve()
    for table, key in PATHS:
        if key in data[table]:
            path = (root / str(data[table][key])).resolve()
            _check(path.is_relative_to(root), f"{table}.{key} trỏ ra ngoài repo: {data[table][key]}")
            _check(path.is_file(), f"{table}.{key}: không có file {data[table][key]}")
            # CRLF checkouts on Windows must give the same id as Linux
            data[table][key] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()[:12]
