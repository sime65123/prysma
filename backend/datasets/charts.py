"""Graphiques : calcul des données d'un graphique à partir du tableau nettoyé, et suggestions automatiques.

Un graphique = un « spec » (JSON) choisi par l'utilisateur ou proposé par la plateforme :
  bar / pie : {"kind", "x": colonne catégorie, "metric": {"fn", "column"?}, "limit"?}
  line      : {"kind", "x": colonne (date ou nombre), "metric", "bucket"?: day|month|year}
  scatter   : {"kind", "x": colonne nombre, "y": colonne nombre}
  histogram : {"kind", "x": colonne nombre, "bins"?}
"""

import re

import numpy as np
import pandas as pd

from . import analysis, profiling

KINDS = ("bar", "pie", "line", "scatter", "histogram")
BUCKETS = {"day": "D", "month": "M", "year": "Y"}
MAX_POINTS = 500
MAX_CATEGORIES = 50
PIE_SLICES = 8
OTHERS = "…"


class ChartError(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def _col(df, name):
    if not isinstance(name, str):
        raise ChartError("invalid_params")
    if name not in df.columns:
        raise ChartError("unknown_column", column=name)
    return name


def _metric(df, spec):
    m = spec.get("metric") or {"fn": "count"}
    if not isinstance(m, dict) or m.get("fn") not in analysis.FUNCTIONS:
        raise ChartError("invalid_params")
    if m["fn"] == "count":
        return {"fn": "count"}
    col = _col(df, m.get("column"))
    if m["fn"] in analysis.NEEDS_NUMBER and not _number(df[col]):
        raise ChartError("not_numeric", column=col)
    if m["fn"] in ("min", "max") and not _number(df[col]):
        raise ChartError("not_numeric", column=col)
    return {"fn": m["fn"], "column": col}


def _grouped(df, key, metric):
    try:
        r = analysis.aggregate(df, {"kind": "aggregate", "group_by": [key], "metrics": [metric]})
    except analysis.AnalysisError as e:
        raise ChartError(e.code, **e.extra) from None
    return r


def _bar_like(df, spec, pie):
    x = _col(df, spec.get("x"))
    metric = _metric(df, spec)
    if df[x].nunique(dropna=True) > 5000:
        raise ChartError("too_many_categories", column=x)
    grouped = df.groupby(x, dropna=True)
    if metric["fn"] == "count":
        s = grouped.size()
    else:
        s = grouped[metric["column"]].agg(metric["fn"])
    s = s.dropna().sort_values(ascending=False, kind="stable")
    limit = spec.get("limit", PIE_SLICES if pie else 20)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_CATEGORIES:
        raise ChartError("invalid_params")
    others = None
    if len(s) > limit:
        rest = s.iloc[limit:]
        s = s.iloc[:limit]
        if pie and metric["fn"] in ("count", "sum"):
            others = float(rest.sum())
    labels = [str(i) for i in s.index]
    values = [float(v) for v in s.to_numpy()]
    if others is not None:
        labels.append(OTHERS)
        values.append(others)
    return {"labels": labels, "values": values, "truncated": len(df.groupby(x, dropna=True)) > limit}


def _line(df, spec):
    x = _col(df, spec.get("x"))
    metric = _metric(df, spec)
    xs = df[x]
    if pd.api.types.is_datetime64_any_dtype(xs):
        bucket = spec.get("bucket", "month")
        if bucket not in BUCKETS:
            raise ChartError("invalid_params")
        key = xs.dt.to_period(BUCKETS[bucket]).dt.start_time
    elif _number(xs):
        key = xs
    else:
        raise ChartError("not_orderable", column=x)
    frame = df.assign(_k=key).dropna(subset=["_k"])
    g = frame.groupby("_k")
    s = g.size() if metric["fn"] == "count" else g[metric["column"]].agg(metric["fn"])
    s = s.dropna().sort_index()
    if len(s) > 2000:
        raise ChartError("too_many_categories", column=x)
    labels = [i.date().isoformat() if isinstance(i, pd.Timestamp) else (i.item() if hasattr(i, "item") else i) for i in s.index]
    return {"labels": labels, "values": [float(v) for v in s.to_numpy()]}


def _scatter(df, spec):
    x, y = _col(df, spec.get("x")), _col(df, spec.get("y"))
    for c in (x, y):
        if not _number(df[c]):
            raise ChartError("not_numeric", column=c)
    pts = df[[x, y]].dropna()
    total = len(pts)
    if total > MAX_POINTS:
        pts = pts.sample(MAX_POINTS, random_state=0).sort_index()
    corr = float(pts[x].corr(pts[y])) if len(pts) > 2 and pts[x].nunique() > 1 and pts[y].nunique() > 1 else None
    return {"points": [[float(a), float(b)] for a, b in pts.to_numpy()], "total": total, "correlation": None if corr is None or np.isnan(corr) else round(corr, 3)}


def _histogram(df, spec):
    x = _col(df, spec.get("x"))
    if not _number(df[x]):
        raise ChartError("not_numeric", column=x)
    bins = spec.get("bins", 12)
    if isinstance(bins, bool) or not isinstance(bins, int) or not 2 <= bins <= 60:
        raise ChartError("invalid_params")
    v = df[x].dropna().to_numpy(dtype="float64")
    v = v[np.isfinite(v)]
    if not len(v):
        raise ChartError("no_data")
    counts, edges = np.histogram(v, bins=bins)
    return {"bins": [{"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(counts[i])} for i in range(len(counts))]}


def chart_data(df: pd.DataFrame, spec: dict) -> dict:
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise ChartError("invalid_params")
    kind = spec["kind"]
    if len(df) == 0:
        raise ChartError("no_data")
    if kind in ("bar", "pie"):
        data = _bar_like(df, spec, kind == "pie")
    elif kind == "line":
        data = _line(df, spec)
    elif kind == "scatter":
        data = _scatter(df, spec)
    else:
        data = _histogram(df, spec)
    return {"kind": kind, **data}


def validate_spec(spec) -> dict:
    """Vérifie la forme d'un spec (sans le tableau) avant de l'enregistrer ; ne garde que les clés connues."""
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise ChartError("invalid_params")
    keep = {"kind", "x", "y", "metric", "limit", "bucket", "bins"}
    out = {k: v for k, v in spec.items() if k in keep}
    for k in ("x", "y"):
        if k in out and (not isinstance(out[k], str) or len(out[k]) > 300):
            raise ChartError("invalid_params")
    m = out.get("metric")
    if m is not None and (not isinstance(m, dict) or set(m) - {"fn", "column"} or m.get("fn") not in analysis.FUNCTIONS):
        raise ChartError("invalid_params")
    if not out.get("x"):
        raise ChartError("invalid_params")
    if out["kind"] == "scatter" and not out.get("y"):
        raise ChartError("invalid_params")
    return out


ID_NAME = re.compile(r"(^|[_\W])(id|uuid|code|ref|reference|index|idx|numero|num)($|[_\W])", re.I)


def _looks_like_id(name: str, s: pd.Series) -> bool:
    """Identifiant : nom évocateur, ou suite 1, 2, 3… Un prix tout différent n'est PAS un identifiant."""
    if ID_NAME.search(name):
        return True
    v = s.dropna()
    return len(v) > 2 and bool((v.diff().dropna() == 1).all())


def suggest(df: pd.DataFrame, profile: dict, limit: int = 8) -> list[dict]:
    """Graphiques utiles proposés automatiquement, du plus informatif au moins informatif."""
    cols = {c["name"]: c for c in profile["columns"]}
    numeric = [n for n, c in cols.items() if c["kind"] == "numeric" and c["unique"] > 1 and not _looks_like_id(n, df[n])]
    cats = [n for n, c in cols.items() if c["kind"] in ("categorical", "text", "boolean") and 2 <= c["unique"] <= 30 and c["missing_pct"] < 60]
    dates = [n for n, c in cols.items() if c["kind"] == "datetime" and c["unique"] > 3]
    out: list[dict] = []
    for d in dates[:1]:
        out.append({"kind": "line", "x": d, "metric": {"fn": "count"}, "bucket": "month", "why": "time"})
        if numeric:
            out.append({"kind": "line", "x": d, "metric": {"fn": "mean", "column": numeric[0]}, "bucket": "month", "why": "time"})
    for cat in cats[:2]:
        out.append({"kind": "bar", "x": cat, "metric": {"fn": "count"}, "why": "count"})
        for num in numeric[:2]:
            out.append({"kind": "bar", "x": cat, "metric": {"fn": "mean", "column": num}, "why": "compare"})
    if len(numeric) >= 2:
        best = None
        sub = df[numeric].dropna(how="all")
        if len(sub) > 2:
            cm = sub.corr(numeric_only=True).abs()
            for i, a in enumerate(numeric):
                for b in numeric[i + 1 :]:
                    v = cm.loc[a, b]
                    if pd.notna(v) and (best is None or v > best[0]):
                        best = (v, a, b)
        if best and best[0] >= 0.3:
            out.append({"kind": "scatter", "x": best[1], "y": best[2], "why": "relation"})
    for num in numeric[:3]:
        out.append({"kind": "histogram", "x": num, "bins": 12, "why": "distribution"})
    for cat in cats[:1]:
        if 2 <= cols[cat]["unique"] <= 6:
            out.append({"kind": "pie", "x": cat, "metric": {"fn": "count"}, "why": "share"})
    # ne garde que ceux qui se calculent réellement
    ok = []
    for spec in out:
        try:
            chart_data(df, {k: v for k, v in spec.items() if k != "why"})
            ok.append(spec)
        except ChartError:
            continue
        if len(ok) >= limit:
            break
    return ok


_ = profiling
