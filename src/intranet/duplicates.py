"""Duplicate and redundant content: identical files and 'copy / v2 / FINAL' variants."""
from __future__ import annotations

import re

import pandas as pd

NOISE = re.compile(r"(\s*-\s*copy|\s*\(\d+\)|\s+v\d+|\s+final)+(?=\.\w+$)", re.IGNORECASE)


def normalise_name(name: str) -> str:
    return NOISE.sub("", name).strip().lower()


def find(docs: pd.DataFrame) -> pd.DataFrame:
    d = docs.copy()
    d["normalised_name"] = d.file_name.map(normalise_name)
    exact = d[d.duplicated("content_hash", keep=False)].copy()
    exact["kind"] = "Identical content"
    exact["keep"] = ~exact.sort_values("modified", ascending=False).duplicated("content_hash").reindex(exact.index)
    variants = d[(d.file_name.str.lower() != d.normalised_name) & ~d.index.isin(exact.index)].copy()
    variants["kind"] = "Copy / version in file name"
    variants["keep"] = False
    out = pd.concat([exact, variants])
    return out[["kind", "content_hash", "site_url", "file_name", "normalised_name", "modified", "size_kb", "keep"]] \
        .sort_values(["kind", "content_hash", "modified"], ascending=[True, True, False]).reset_index(drop=True)


def reclaimable_mb(dups: pd.DataFrame) -> float:
    return round(dups.loc[(dups.kind == "Identical content") & (~dups.keep), "size_kb"].sum() / 1024, 1)
