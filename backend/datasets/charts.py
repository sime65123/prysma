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

KINDS = ("bar", "pie", "line", "area", "scatter", "histogram", "boxplot", "heatmap")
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


MAX_METRICS = 4
MAX_RAW = 200


def _one_metric(df, m, *, allow_raw=False):
    if not isinstance(m, dict) or m.get("fn") not in analysis.FUNCTIONS + (("raw",) if allow_raw else ()):
        raise ChartError("invalid_params")
    if m["fn"] == "count":
        return {"fn": "count"}
    col = _col(df, m.get("column"))
    if m["fn"] in (analysis.NEEDS_NUMBER | {"min", "max", "raw"}) and not _number(df[col]):
        raise ChartError("not_numeric", column=col)
    return {"fn": m["fn"], "column": col}


def _metric(df, spec):
    return _one_metric(df, spec.get("metric") or {"fn": "count"})


def _metrics(df, spec, *, allow_raw=False):
    """Une ou plusieurs mesures (axe Y). `metrics` prime sur `metric`."""
    raw = spec.get("metrics")
    if raw is None:
        raw = [spec.get("metric") or {"fn": "count"}]
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_METRICS:
        raise ChartError("invalid_params")
    out = [_one_metric(df, m, allow_raw=allow_raw) for m in raw]
    names = [metric_name(m) for m in out]
    if len(set(names)) != len(names):
        raise ChartError("invalid_params")
    if any(m["fn"] == "raw" for m in out) and len(out) > 1:
        raise ChartError("invalid_params")
    return out


def metric_name(m: dict) -> str:
    return f"{m['fn']}|{m.get('column', '')}"


def _raw(df, spec, x_key, kind):  # noqa: C901
    """Valeurs brutes (aucun calcul) : une barre ou un point par ligne, limité à MAX_RAW lignes."""
    m = _metrics(df, spec, allow_raw=True)[0]
    sort = _sort_of(spec, "label" if kind != "bar" else "value_desc")
    limit = spec.get("limit", 50)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_RAW:
        raise ChartError("invalid_params")
    frame = pd.DataFrame({"_x": x_key, "_y": df[m["column"]]}).dropna()
    if sort == "label":
        frame = frame.sort_values("_x", kind="stable")
    else:
        frame = frame.sort_values("_y", ascending=(sort == "value_asc"), kind="stable")
    truncated = len(frame) > limit
    frame = frame.head(limit)
    labels = [i.date().isoformat() if isinstance(i, pd.Timestamp) else (str(i) if not isinstance(i, (int, float)) else i) for i in frame["_x"]]
    return {"labels": labels, "values": [float(v) for v in frame["_y"]], "truncated": truncated}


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


def _build_multi(df, x_key, metrics, *, sort, limit):
    """Plusieurs mesures côte à côte (une série par mesure), classées d'après la première."""
    frame = df.assign(_x=x_key).dropna(subset=["_x"])
    g = frame.groupby("_x")
    wide = pd.DataFrame({metric_name(m): _agg(g, m) for m in metrics}).dropna(how="all")
    first = wide.iloc[:, 0].fillna(-np.inf)
    keep = first.sort_values(ascending=False, kind="stable").index[:limit]
    truncated = len(wide) > limit
    wide = wide.loc[keep]
    order = _order(wide.iloc[:, 0], sort).index
    wide = wide.reindex(order)
    labels = [i.date().isoformat() if isinstance(i, pd.Timestamp) else (i.item() if hasattr(i, "item") else i) for i in wide.index]
    labels = [str(i) if isinstance(i, str) else i for i in labels]
    series = [{"name": c, "values": [None if pd.isna(v) else float(v) for v in wide[c].to_numpy()]} for c in wide.columns]
    return {"labels": labels, "values": series[0]["values"], "series": series, "truncated": truncated}


def _limit_of(spec, default):
    limit = spec.get("limit", default)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_CATEGORIES:
        raise ChartError("invalid_params")
    return limit


def _bar_like(df, spec, pie):
    x = _col(df, spec.get("x"))
    if df[x].nunique(dropna=True) > 5000 and not _is_raw(spec):
        raise ChartError("too_many_categories", column=x)
    if _is_raw(spec) and not pie:
        return _raw(df, spec, df[x], "bar")
    metrics = _metrics(df, spec)
    if len(metrics) > 1 and not pie:
        if spec.get("series"):
            raise ChartError("invalid_params")
        return _build_multi(df, df[x], metrics, sort=_sort_of(spec, "value_desc"), limit=_limit_of(spec, 20))
    return _build(df, df[x], metrics[0], spec, sort=_sort_of(spec, "value_desc"), limit=_limit_of(spec, PIE_SLICES if pie else 20), pie=pie)


def _line(df, spec):
    """Courbe ou aire : x peut être une date (regroupée par jour/mois/année), un nombre ou une catégorie."""
    x = _col(df, spec.get("x"))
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
    if _is_raw(spec):
        return _raw(df, spec, df[x], "line")
    if key.nunique(dropna=True) > 2000:
        raise ChartError("too_many_categories", column=x)
    metrics = _metrics(df, spec)
    limit = 2000 if sort == "label" and (pd.api.types.is_datetime64_any_dtype(xs) or _number(xs)) else _limit_of(spec, 30)
    if len(metrics) > 1:
        if spec.get("series"):
            raise ChartError("invalid_params")
        return _build_multi(df, key, metrics, sort=sort, limit=limit)
    return _build(df, key, metrics[0], spec, sort=sort, limit=limit)


def _is_raw(spec) -> bool:
    m = spec.get("metric")
    return isinstance(m, dict) and m.get("fn") == "raw"


def _scatter(df, spec):
    x, y = _col(df, spec.get("x")), _col(df, spec.get("y"))
    if x == y:
        raise ChartError("invalid_params")
    size = spec.get("size")
    names = {"x": x, "y": y}
    if size:
        names["s"] = _col(df, size)
    for c in set(names.values()):
        if not _number(df[c]):
            raise ChartError("not_numeric", column=c)
    group = spec.get("series")
    if group:
        group = _col(df, group)
    frame = pd.DataFrame({k: df[v] for k, v in names.items()})
    keys = list(names)
    if group:
        top = df[group].value_counts().index[:MAX_SERIES]
        frame["_g"] = df[group].where(df[group].isin(top), OTHERS).astype("object")
        frame = frame[df[group].notna()]
    frame = frame.dropna(subset=keys)
    total = len(frame)
    if total > MAX_POINTS:
        frame = frame.sample(MAX_POINTS, random_state=0).sort_index()
    corr = float(frame["x"].corr(frame["y"])) if len(frame) > 2 and frame["x"].nunique() > 1 and frame["y"].nunique() > 1 else None

    def pts(f):
        return [[float(v) for v in row] for row in f[keys].to_numpy()]

    out = {"points": pts(frame), "total": total, "correlation": None if corr is None or np.isnan(corr) else round(corr, 3), "sized": bool(size)}
    if group:
        out["groups"] = [{"name": str(n), "points": pts(f)} for n, f in frame.groupby("_g", sort=True)]
    return out


def _boxplot(df, spec):
    y = _col(df, spec.get("y"))
    if not _number(df[y]):
        raise ChartError("not_numeric", column=y)
    gname = spec.get("x")
    limit = _limit_of(spec, 12)
    if gname:
        g = _col(df, gname)
        frame = df[[g, y]].dropna()
        top = frame[g].value_counts().index[:limit]
        parts = [(str(k), frame.loc[frame[g] == k, y]) for k in top]
    else:
        parts = [(y, df[y].dropna())]
    boxes = []
    for name, v in parts:
        v = v[np.isfinite(v)]
        if not len(v):
            continue
        q1, med, q3 = (float(q) for q in v.quantile([0.25, 0.5, 0.75]))
        iqr = q3 - q1
        inside = v[(v >= q1 - 1.5 * iqr) & (v <= q3 + 1.5 * iqr)]
        out = v[(v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)]
        boxes.append({"name": name, "min": float(inside.min()), "q1": q1, "median": med, "q3": q3, "max": float(inside.max()), "count": int(len(v)), "outliers": [float(o) for o in out.head(20)], "n_outliers": int(len(out))})
    if not boxes:
        raise ChartError("no_data")
    return {"boxes": boxes}


def _heatmap(df, spec):
    x, y = _col(df, spec.get("x")), _col(df, spec.get("y"))
    if x == y:
        raise ChartError("invalid_params")
    metric = _metric(df, spec)
    top = _limit_of(spec, 12)
    xs = df[x].value_counts().index[:top]
    ys = df[y].value_counts().index[:top]
    frame = df[df[x].isin(xs) & df[y].isin(ys)]
    g = frame.groupby([x, y])
    s = _agg(g, metric).dropna()
    if s.empty:
        raise ChartError("no_data")
    xl, yl = [str(i) for i in xs], [str(i) for i in ys]
    cells = [[xl.index(str(a)), yl.index(str(b)), float(v)] for (a, b), v in s.items()]
    return {"x_labels": xl, "y_labels": yl, "cells": cells, "min": float(s.min()), "max": float(s.max())}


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


FILTER_OPS = ("eq", "ne", "in", "gt", "gte", "lt", "lte", "contains", "isnull", "notnull")
MAX_FILTERS = 5


def apply_filters(df: pd.DataFrame, filters) -> pd.DataFrame:
    """Garde seulement les lignes qui respectent tous les filtres {column, op, value}."""
    if filters is None:
        return df
    if not isinstance(filters, list) or len(filters) > MAX_FILTERS:
        raise ChartError("invalid_params")
    mask = pd.Series(True, index=df.index)
    for f in filters:
        if not isinstance(f, dict) or f.get("op") not in FILTER_OPS:
            raise ChartError("invalid_params")
        col, op, val = _col(df, f.get("column")), f["op"], f.get("value")
        s = df[col]
        if op == "isnull":
            m = s.isna()
        elif op == "notnull":
            m = s.notna()
        elif op == "in":
            if not isinstance(val, list) or not val or len(val) > 200 or not all(isinstance(v, (str, int, float)) and not isinstance(v, bool) for v in val):
                raise ChartError("invalid_params")
            m = s.astype(str).isin([str(v) for v in val]) & s.notna()
        elif op == "contains":
            if not isinstance(val, str) or not val or len(val) > 200:
                raise ChartError("invalid_params")
            m = s.astype(str).str.contains(val, case=False, regex=False, na=False)
        else:
            if isinstance(val, bool) or not isinstance(val, (str, int, float)) or (isinstance(val, str) and len(val) > 200):
                raise ChartError("invalid_params")
            if op in ("eq", "ne"):
                if _number(s):
                    try:
                        m = s == float(val)
                    except ValueError:
                        raise ChartError("invalid_params") from None
                else:
                    m = s.astype(str) == str(val)
                m = m & s.notna()
                if op == "ne":
                    m = ~m
            else:
                if _number(s):
                    try:
                        v = float(val)
                    except ValueError:
                        raise ChartError("invalid_params") from None
                elif pd.api.types.is_datetime64_any_dtype(s):
                    v = pd.to_datetime(val, errors="coerce")
                    if pd.isna(v):
                        raise ChartError("invalid_params")
                else:
                    raise ChartError("not_orderable", column=col)
                m = {"gt": s > v, "gte": s >= v, "lt": s < v, "lte": s <= v}[op]
        mask &= m.fillna(False)
    return df[mask]


def chart_data(df: pd.DataFrame, spec: dict) -> dict:
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise ChartError("invalid_params")
    kind = spec["kind"]
    df = apply_filters(df, spec.get("filters"))
    if len(df) == 0:
        raise ChartError("no_data")
    if kind in ("bar", "pie"):
        data = _bar_like(df, spec, kind == "pie")
    elif kind in ("line", "area"):
        data = _line(df, spec)
    elif kind == "scatter":
        data = _scatter(df, spec)
    elif kind == "boxplot":
        data = _boxplot(df, spec)
    elif kind == "heatmap":
        data = _heatmap(df, spec)
    else:
        data = _histogram(df, spec)
    return {"kind": kind, **data}


def validate_spec(spec) -> dict:
    """Vérifie la forme d'un spec (sans le tableau) avant de l'enregistrer ; ne garde que les clés connues."""
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise ChartError("invalid_params")
    keep = {"kind", "x", "y", "metric", "metrics", "limit", "bucket", "bins", "series", "stack", "sort", "size", "filters"}
    out = {k: v for k, v in spec.items() if k in keep}
    if "stack" in out and not isinstance(out["stack"], bool):
        raise ChartError("invalid_params")
    for k in ("x", "y", "series", "sort", "size"):
        if k in out and (not isinstance(out[k], str) or len(out[k]) > 300):
            raise ChartError("invalid_params")
    for m in [out.get("metric")] + list(out.get("metrics") or []) if isinstance(out.get("metrics", []), list) else [None]:
        if m is not None and (not isinstance(m, dict) or set(m) - {"fn", "column"} or m.get("fn") not in analysis.FUNCTIONS + ("raw",)):
            raise ChartError("invalid_params")
    if "metrics" in out and (not isinstance(out["metrics"], list) or len(out["metrics"]) > MAX_METRICS):
        raise ChartError("invalid_params")
    if "filters" in out:
        f = out["filters"]
        if not isinstance(f, list) or len(f) > MAX_FILTERS or any(not isinstance(i, dict) or set(i) - {"column", "op", "value"} or i.get("op") not in FILTER_OPS or not isinstance(i.get("column"), str) for i in f):
            raise ChartError("invalid_params")
    kind = out["kind"]
    need = {"boxplot": ("y",), "scatter": ("x", "y"), "heatmap": ("x", "y")}.get(kind, ("x",))
    if any(not out.get(k) for k in need):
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
