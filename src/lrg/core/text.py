"""Text normalisation and overlap scores, standard library only."""

import re
import unicodedata
from collections import Counter


def normalize(s: str) -> str:
    """NFC, lowercase, no surrounding spaces; diacritics are kept. Same as Phase 0 scoring."""
    return unicodedata.normalize("NFC", s).lower().strip()


def f1(hits: int, total: int) -> float:
    """total is len(a) + len(b); two empty sides agree."""
    return 2 * hits / total if total else 1.0


def token_f1(a: str, b: str) -> float:
    x, y = (Counter(re.findall(r"\w+", normalize(s))) for s in (a, b))
    return f1((x & y).total(), x.total() + y.total())


def chrf(hyp: str, ref: str) -> float:
    """chrF2 on character 1- to 6-grams, spaces ignored, lowercased."""
    h, r = ("".join(normalize(s).split()) for s in (hyp, ref))
    precision, recall = [], []
    for n in range(1, 7):
        a, b = (Counter(s[i : i + n] for i in range(len(s) - n + 1)) for s in (h, r))
        if a and b:
            hits = (a & b).total()
            precision.append(hits / a.total())
            recall.append(hits / b.total())
    if not precision:
        return float(h == r)
    p, q = sum(precision) / len(precision), sum(recall) / len(recall)
    return 5 * p * q / (4 * p + q) if p + q else 0.0
