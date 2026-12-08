"""Combiner des jeux de données : jointure (côte à côte, sur des colonnes clés) ou empilement (lignes à la suite)."""

import pandas as pd
from django.conf import settings

HOW = {"inner", "left", "right", "outer"}
MAX_KEYS = 5
SAMPLE_ROWS = 8


class CombineError(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _key_columns(df: pd.DataFrame, cols, side: str) -> list[str]:
    if not isinstance(cols, list) or not 1 <= len(cols) <= MAX_KEYS or not all(isinstance(c, str) for c in cols):
        raise CombineError("invalid_keys")
    for c in cols:
        if c not in df.columns:
            raise CombineError("unknown_column", column=c, side=side)
    return cols


def _family(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "bool"
    if pd.api.types.is_numeric_dtype(s):
        return "number"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    return "text"


def _protect_nulls(df: pd.DataFrame, cols: list[str], tag: str) -> pd.DataFrame:
    """Une clé vide n'est égale à rien (pas même à une autre clé vide), comme en SQL : on la rend unique."""
    out = df.copy()
    for c in cols:
        null = out[c].isna()
        if null.any():
            col = out[c].astype(object)
            col[null] = [f"{tag}{i}" for i in out.index[null]]
            out[c] = col
    return out


def _expected_rows(left: pd.DataFrame, right: pd.DataFrame, lk: list[str], rk: list[str], how: str) -> int:
    lc = left.groupby(lk, dropna=False).size()
    rc = right.groupby(rk, dropna=False).size()
    lc.index.names = rc.index.names = list(range(len(lk)))
    both = lc.mul(rc, fill_value=0)
    matched = int((lc.reindex(both.index, fill_value=0) * rc.reindex(both.index, fill_value=0)).sum())
    left_only = int(lc[~lc.index.isin(rc.index)].sum())
    right_only = int(rc[~rc.index.isin(lc.index)].sum())
    return matched + (left_only if how in ("left", "outer") else 0) + (right_only if how in ("right", "outer") else 0)


def join_frames(left: pd.DataFrame, right: pd.DataFrame, params: dict) -> tuple[pd.DataFrame, dict]:
    how = params.get("how")
    if how not in HOW:
        raise CombineError("invalid_how")
    lk = _key_columns(left, params.get("left_on"), "left")
    rk = _key_columns(right, params.get("right_on"), "right")
    if len(lk) != len(rk):
        raise CombineError("invalid_keys")
    for a, b in zip(lk, rk):
        if _family(left[a]) != _family(right[b]):
            raise CombineError("incompatible_keys", left=a, right=b)

    left_p, right_p = _protect_nulls(left, lk, "\u0000L"), _protect_nulls(right, rk, "\u0000R")
    if _expected_rows(left_p, right_p, lk, rk, how) > settings.MAX_DATASET_ROWS:
        raise CombineError("result_too_large")
    merged = left_p.merge(right_p, how=how, left_on=lk, right_on=rk, suffixes=("_left", "_right"), indicator=True)
    status = merged.pop("_merge")
    for c in merged.columns:  # les clés vides retrouvent leur vraie valeur : vide
        if merged[c].dtype == object:
            merged[c] = merged[c].where(~merged[c].astype(str).str.startswith(("\u0000L", "\u0000R")))
    merged = merged.infer_objects().reset_index(drop=True)
    if merged.shape[1] > settings.MAX_DATASET_COLUMNS:
        raise CombineError("too_many_columns")
    report = {
        "rows": len(merged), "left_rows": len(left), "right_rows": len(right),
        "both": int((status == "both").sum()), "left_only": int((status == "left_only").sum()), "right_only": int((status == "right_only").sum()),
    }
    return merged, report


def concat_frames(frames: list[pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    if not 2 <= len(frames) <= 10:
        raise CombineError("invalid_datasets")
    total = sum(len(f) for f in frames)
    if total > settings.MAX_DATASET_ROWS:
        raise CombineError("result_too_large")
    names = [list(f.columns) for f in frames]
    union = list(dict.fromkeys(c for cols in names for c in cols))
    if len(union) > settings.MAX_DATASET_COLUMNS:
        raise CombineError("too_many_columns")
    for c in union:
        fams = {_family(f[c]) for f in frames if c in f.columns}
        if len(fams) > 1:
            raise CombineError("incompatible_columns", column=c)
    out = pd.concat(frames, ignore_index=True, sort=False)[union]
    common = [c for c in union if all(c in cols for cols in names)]
    return out, {"rows": len(out), "parts": [len(f) for f in frames], "columns_in_all": len(common), "columns_partial": [c for c in union if c not in common]}
