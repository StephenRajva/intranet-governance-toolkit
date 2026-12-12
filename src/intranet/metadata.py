"""Metadata compliance against a controlled term store: missing values, synonyms and misspellings."""
from __future__ import annotations

import difflib
import json
from pathlib import Path

import pandas as pd

FUZZY_CUTOFF = 0.8


def load_terms(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve(value, field_terms: dict) -> tuple[str, str | None]:
    """Return (match_type, canonical_term). match_type: exact | synonym | fuzzy | missing | unknown."""
    if value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == "":
        return "missing", None
    v = str(value).strip()
    lower = {t.lower(): t for t in field_terms}
    if v in field_terms:
        return "exact", v
    if v.lower() in lower:
        return "synonym", lower[v.lower()]  # case variant
    for term, syns in field_terms.items():
        if v.lower() in (s.lower() for s in syns):
            return "synonym", term
    candidates = list(lower) + [s.lower() for syns in field_terms.values() for s in syns]
    best = difflib.get_close_matches(v.lower(), candidates, n=1, cutoff=FUZZY_CUTOFF)
    if best:
        b = best[0]
        canon = lower.get(b) or next(t for t, syns in field_terms.items() if b in (s.lower() for s in syns))
        return "fuzzy", canon
    return "unknown", None


def audit(docs: pd.DataFrame, terms: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (issues, per-site compliance). Every non-exact value becomes an issue row with a suggested fix."""
    issues = []
    ok = pd.Series(True, index=docs.index)
    for field, spec in terms.items():
        for idx, val in docs[field].items():
            kind, canon = resolve(val, spec["terms"])
            if kind == "exact":
                continue
            ok[idx] = False
            issues.append({"site_url": docs.at[idx, "site_url"], "file_name": docs.at[idx, "file_name"], "field": field,
                           "current_value": "" if kind == "missing" else str(val), "issue": kind,
                           "suggested_value": canon or "", "auto_fixable": kind in {"synonym", "fuzzy"}})
    per_site = docs.assign(compliant=ok).groupby("site_url").agg(documents=("file_name", "size"),
                                                                 compliant=("compliant", "sum"))
    per_site["compliance_pct"] = (100 * per_site.compliant / per_site.documents).round(1)
    return pd.DataFrame(issues), per_site.reset_index().sort_values("compliance_pct")
