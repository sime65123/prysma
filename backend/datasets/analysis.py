"""Calculs d'analyse sur le tableau nettoyé : regroupements (moyenne par ville…) et classements (top 5…).

Fonctions pures : (df, spec) -> {"columns", "rows", "n_rows"}. Les graphiques s'appuieront sur les mêmes calculs.
"""

import pandas as pd

from . import profiling

FUNCTIONS = ("count", "sum", "mean", "median", "min", "max")
NEEDS_NUMBER = {"sum", "mean", "median"}
MAX_GROUP_COLUMNS = 2
MAX_METRICS = 6
MAX_LIMIT = 1000
MAX_RESULT_ROWS = 5000


class AnalysisError(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _col(df: pd.DataFrame, name) -> str:
    if not isinstance(name, str):
        raise AnalysisError("invalid_params")
    if name not in df.columns:
        raise AnalysisError("unknown_column", column=name)
    return name


def _is_number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def _limit(spec: dict, default: int | None = None) -> int | None:
    limit = spec.get("limit", default)
    if limit is None:
        return None
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_LIMIT:
        raise AnalysisError("invalid_params")
    return limit


def _result(df: pd.DataFrame) -> dict:
    return {"columns": [str(c) for c in df.columns], "rows": profiling.preview_rows(df), "n_rows": len(df)}


def aggregate(df: pd.DataFrame, spec: dict) -> dict:
    group_by = spec.get("group_by", [])
    metrics = spec.get("metrics")
    if not isinstance(group_by, list) or len(group_by) > MAX_GROUP_COLUMNS or len(set(group_by)) != len(group_by):
        raise AnalysisError("invalid_params")
    if not isinstance(metrics, list) or not 1 <= len(metrics) <= MAX_METRICS:
        raise AnalysisError("invalid_params")
    keys = [_col(df, c) for c in group_by]

    named: dict[str, tuple[str, str]] = {}
    for m in metrics:
        if not isinstance(m, dict) or m.get("fn") not in FUNCTIONS:
            raise AnalysisError("invalid_params")
        fn = m["fn"]
        if fn == "count" and m.get("column") is None:
            named["count"] = (keys[0] if keys else df.columns[0], "size")
            continue
        col = _col(df, m.get("column"))
        s = df[col]
        if fn in NEEDS_NUMBER and not _is_number(s):
            raise AnalysisError("not_numeric", column=col)
        if fn in ("min", "max") and not (_is_number(s) or pd.api.types.is_datetime64_any_dtype(s)):
            raise AnalysisError("not_numeric", column=col)
        named[f"{fn}_{col}"] = (col, fn)
    if len(named) != len(metrics):
        raise AnalysisError("invalid_params")

    if keys:
        grouped = df.groupby(keys, dropna=True, sort=True)
        out = pd.DataFrame({name: (grouped.size() if fn == "size" else grouped[col].agg(fn)) for name, (col, fn) in named.items()}).reset_index()
    else:
        row = {name: (len(df) if fn == "size" else getattr(df[col], fn)()) for name, (col, fn) in named.items()}
        out = pd.DataFrame([row])
    if len(out) > MAX_RESULT_ROWS:
        raise AnalysisError("too_many_groups", max=MAX_RESULT_ROWS)

    sort = spec.get("sort")
    if sort is not None:
        if not isinstance(sort, dict) or sort.get("by") not in out.columns:
            raise AnalysisError("invalid_params")
        out = out.sort_values(sort["by"], ascending=not bool(sort.get("desc", True)), kind="stable", na_position="last")
    limit = _limit(spec)
    if limit:
        out = out.head(limit)
    return _result(out.reset_index(drop=True))


def rank(df: pd.DataFrame, spec: dict) -> dict:
    """Les N lignes aux valeurs les plus hautes (ou basses) d'une colonne."""
    by = _col(df, spec.get("sort_by"))
    if not (_is_number(df[by]) or pd.api.types.is_datetime64_any_dtype(df[by])):
        raise AnalysisError("not_numeric", column=by)
    cols = spec.get("columns")
    if cols is None:
        cols = list(df.columns)
    elif not isinstance(cols, list) or not cols or len(set(cols)) != len(cols):
        raise AnalysisError("invalid_params")
    cols = [_col(df, c) for c in cols]
    limit = _limit(spec, 5)
    out = df[cols].assign(**({} if by in cols else {by: df[by]}))
    out = out.loc[df[by].sort_values(ascending=not bool(spec.get("desc", True)), kind="stable", na_position="last").index].head(limit)
    return _result(out.reset_index(drop=True))


def run(df: pd.DataFrame, spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise AnalysisError("invalid_params")
    kind = spec.get("kind")
    if kind == "aggregate":
        return aggregate(df, spec)
    if kind == "rank":
        return rank(df, spec)
    raise AnalysisError("invalid_params")
