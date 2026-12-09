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

KINDS = ("bar", "pie", "line", "area", "scatter", "histogram")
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


SORTS = ("value_desc", "value_asc", "label")
MAX_SERIES = 6


def _agg(grouped, metric):
    return grouped.size() if metric["fn"] == "count" else grouped[metric["column"]].agg(metric["fn"])


def _series_key(df, spec, x):
    """Colonne de découpage (une couleur par valeur) : les valeurs les plus fréquentes, le reste devient « … »."""
    name = spec.get("series")
    if not name:
        return None
    col = _col(df, name)
    if col == x:
        raise ChartError("invalid_params")
    top = df[col].value_counts().index[:MAX_SERIES]
    return df[col].where(df[col].isin(top), OTHERS).where(df[col].notna()).astype("object")


def _order(s: pd.Series, sort: str) -> pd.Series:
    if sort == "label":
        return s.sort_index()
    return s.sort_values(ascending=(sort == "value_asc"), kind="stable")


def _sort_of(spec, default):
    sort = spec.get("sort", default)
    if sort not in SORTS:
        raise ChartError("invalid_params")
    return sort


def _build(df, x_key, metric, spec, *, sort, limit, pie=False):
    """Valeurs par catégorie (x_key), avec en option plusieurs séries. Renvoie le dict de données."""
    key = _series_key(df, spec, x_key.name)
    frame = df.assign(_x=x_key).dropna(subset=["_x"])
    total = _agg(frame.groupby("_x"), metric).dropna()
    chosen = total.sort_values(ascending=False, kind="stable")
    truncated = len(chosen) > limit
    keep = chosen.index[:limit]
    others = None
    if truncated and pie and metric["fn"] in ("count", "sum"):
        others = float(chosen.iloc[limit:].sum())
    order = _order(total.loc[keep], sort)
    labels = [i.date().isoformat() if isinstance(i, pd.Timestamp) else (i.item() if hasattr(i, "item") else i) for i in order.index]
    labels = [str(i) if isinstance(i, str) or pie or isinstance(i, bool) else i for i in labels]
    if key is None or pie:
        values = [float(v) for v in order.to_numpy()]
        if others is not None:
            labels.append(OTHERS)
            values.append(others)
        return {"labels": labels, "values": values, "truncated": truncated}
    frame = frame.assign(_s=key.loc[frame.index]).dropna(subset=["_s"])
    frame = frame[frame["_x"].isin(keep)]
    wide = _agg(frame.groupby(["_x", "_s"]), metric).unstack("_s").reindex(order.index)
    if metric["fn"] in ("count", "sum"):
        wide = wide.fillna(0)
    series = [{"name": str(c), "values": [None if pd.isna(v) else float(v) for v in wide[c].to_numpy()]} for c in wide.columns]
    return {"labels": labels, "values": [float(v) for v in order.to_numpy()], "series": series, "truncated": truncated}


def _limit_of(spec, default):
    limit = spec.get("limit", default)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_CATEGORIES:
        raise ChartError("invalid_params")
    return limit


def _bar_like(df, spec, pie):
    x = _col(df, spec.get("x"))
    metric = _metric(df, spec)
    if df[x].nunique(dropna=True) > 5000:
        raise ChartError("too_many_categories", column=x)
    return _build(df, df[x], metric, spec, sort=_sort_of(spec, "value_desc"), limit=_limit_of(spec, PIE_SLICES if pie else 20), pie=pie)


def _line(df, spec):
    """Courbe ou aire : x peut être une date (regroupée par jour/mois/année), un nombre ou une catégorie."""
    x = _col(df, spec.get("x"))
    metric = _metric(df, spec)
    xs = df[x]
    if pd.api.types.is_datetime64_any_dtype(xs):
        bucket = spec.get("bucket", "month")
        if bucket not in BUCKETS:
            raise ChartError("invalid_params")
        key = xs.dt.to_period(BUCKETS[bucket]).dt.start_time
        sort = "label"
    else:
        key = xs
        sort = _sort_of(spec, "label")
    key = key.rename(x)
    if key.nunique(dropna=True) > 2000:
        raise ChartError("too_many_categories", column=x)
    limit = 2000 if sort == "label" and (pd.api.types.is_datetime64_any_dtype(xs) or _number(xs)) else _limit_of(spec, 30)
    return _build(df, key, metric, spec, sort=sort, limit=limit)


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
    elif kind in ("line", "area"):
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
    keep = {"kind", "x", "y", "metric", "limit", "bucket", "bins", "series", "stack", "sort"}
    out = {k: v for k, v in spec.items() if k in keep}
    if "stack" in out and not isinstance(out["stack"], bool):
        raise ChartError("invalid_params")
    for k in ("x", "y", "series", "sort"):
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
        for num in numeric[:1]:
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
