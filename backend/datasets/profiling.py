"""Profilage d'un tableau : type de chaque colonne, valeurs manquantes, statistiques, problèmes repérés.

Le résultat est un dictionnaire JSON pur (pas de NaN, pas de types numpy).
Chaque problème est un code (`warnings`) que l'interface traduit et explique.
"""

import math
import re

import numpy as np
import pandas as pd

HIGH_MISSING_PCT = 40.0
CATEGORY_MAX_UNIQUE = 50
HIST_BINS = 12
TOP_VALUES = 8
DATE_SAMPLE = 1000


def _num(x):
    """Nombre Python sûr pour JSON (NaN et infinis deviennent None)."""
    if x is None:
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, 6)


def _is_datetime_like(values: pd.Series) -> bool:
    """Vrai si au moins 90 % d'un échantillon de textes se lit comme une date."""
    sample = values.dropna().astype(str).head(DATE_SAMPLE)
    if sample.empty or not sample.str.contains(r"\d").all():
        return False
    # Une date contient un séparateur (- / . : espace) : évite de prendre « 20240101 » ou des codes pour des dates.
    if not sample.str.contains(r"[-/.: ]").mean() > 0.9:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed", dayfirst=False)
    return parsed.notna().mean() >= 0.9


# Unités et devises courantes écrites autour d'un nombre (« 38 467 675 FCFA », « 45 m² », « 12,5 € »).
UNITS = re.compile(r"(?i)(?<![a-z])(f\s?cfa|fcfa|xaf|xof|cfa|eur|euros?|usd|dollars?|m²|m2|km2|km²|kg|cm|mm)(?![a-z])|[€$£]")
THOUSANDS = re.compile(r"^-?\d{1,3}([ \u00a0]\d{3})+([.,]\d+)?$")


def parse_numbers(text: pd.Series) -> pd.Series:
    """Texte -> nombres. Accepte la virgule décimale et l'espace comme séparateur de milliers (« 1 250,5 »).

    Un espace n'est retiré que s'il sépare des groupes de 3 chiffres : « 655 12 34 56 » (téléphone) reste du texte.
    """
    t = text.astype(str).str.strip()
    t = t.str.replace(UNITS, "", regex=True).str.strip()
    grouped = t.str.match(THOUSANDS)
    t = t.where(~grouped, t.str.replace(r"[ \u00a0]", "", regex=True))
    dots = t.str.match(r"^-?\d{1,3}(\.\d{3}){2,}$")  # « 38.467.675 » : sans ambiguïté, les points sont des milliers
    t = t.where(~dots, t.str.replace(".", "", regex=False))
    return pd.to_numeric(t.str.replace(",", ".", regex=False), errors="coerce")


def infer_kind(s: pd.Series) -> tuple[str, pd.Series]:
    """Renvoie (type, série convertie). Types : empty, boolean, numeric, datetime, categorical, text."""
    non_null = s.dropna()
    if non_null.empty:
        return "empty", s
    if pd.api.types.is_bool_dtype(s):
        return "boolean", s
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime", s
    if pd.api.types.is_numeric_dtype(s):
        return "numeric", s.replace([np.inf, -np.inf], np.nan)
    as_text = non_null.astype(str).str.strip()
    lowered = set(as_text.str.lower().unique())
    if lowered <= {"true", "false", "vrai", "faux", "yes", "no", "oui", "non"} and len(lowered) <= 2:
        return "boolean", s
    # Nombres écrits comme du texte (« 1 250,5 » n'est volontairement pas deviné : trop ambigu).
    numeric = parse_numbers(as_text)
    if numeric.notna().all():
        return "numeric", parse_numbers(s.where(s.isna(), s.astype(str))).where(s.notna())
    if _is_datetime_like(s):
        return "datetime", pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=False)
    n_unique = non_null.nunique()
    if n_unique <= CATEGORY_MAX_UNIQUE and n_unique / len(non_null) <= 0.5:
        return "categorical", s
    return "text", s


def _histogram(values: np.ndarray) -> dict:
    counts, edges = np.histogram(values, bins=min(HIST_BINS, max(1, len(np.unique(values)))))
    return {"counts": [int(c) for c in counts], "edges": [_num(e) for e in edges]}


def _numeric(s: pd.Series) -> dict:
    v = s.dropna()
    q1, med, q3 = (_num(x) for x in v.quantile([0.25, 0.5, 0.75]))
    iqr = (q3 - q1) if q1 is not None and q3 is not None else 0
    outliers = int(((v < q1 - 1.5 * iqr) | (v > q3 + 1.5 * iqr)).sum()) if iqr else 0
    return {
        "min": _num(v.min()), "max": _num(v.max()), "mean": _num(v.mean()), "median": med,
        "std": _num(v.std()) if len(v) > 1 else None, "q1": q1, "q3": q3,
        "zeros": int((v == 0).sum()), "negatives": int((v < 0).sum()), "outliers": outliers,
        "histogram": _histogram(v.to_numpy(dtype=float)),
    }


def _datetime(s: pd.Series) -> dict:
    v = s.dropna()
    lo, hi = v.min(), v.max()
    stamps = v.astype("int64").to_numpy(dtype=float)
    hist = _histogram(stamps)
    hist["edges"] = [pd.Timestamp(int(e)).isoformat() if e is not None else None for e in hist["edges"]]
    return {"min": lo.isoformat(), "max": hi.isoformat(), "span_days": int((hi - lo).days), "histogram": hist}


def _top(s: pd.Series) -> list[dict]:
    counts = s.dropna().astype(str).value_counts().head(TOP_VALUES)
    return [{"value": str(k)[:80], "count": int(c)} for k, c in counts.items()]


def profile_column(name: str, raw: pd.Series) -> dict:
    n = len(raw)
    kind, s = infer_kind(raw)
    missing = int(s.isna().sum())
    non_null = s.dropna()
    unique = int(non_null.nunique())
    warnings: list[str] = []

    col = {
        "name": name,
        "kind": kind,
        "dtype": str(raw.dtype),
        "missing": missing,
        "missing_pct": round(100 * missing / n, 2) if n else 0.0,
        "unique": unique,
        "sample": [str(x)[:60] for x in raw.dropna().head(5)],
    }

    if kind == "empty":
        warnings.append("empty")
    else:
        if col["missing_pct"] >= HIGH_MISSING_PCT:
            warnings.append("high_missing")
        if unique == 1 and len(non_null) > 1:
            warnings.append("constant")
        if kind == "numeric":
            col["stats"] = _numeric(s)
            if not pd.api.types.is_numeric_dtype(raw):
                warnings.append("numbers_as_text")
            if col["stats"]["outliers"]:
                warnings.append("outliers")
            if unique == len(non_null) and len(non_null) > 20 and (non_null % 1 == 0).all():
                warnings.append("likely_id")
        elif kind == "datetime":
            col["stats"] = _datetime(s)
        elif kind == "boolean":
            truthy = s.astype(str).str.strip().str.lower().isin({"true", "vrai", "yes", "oui", "1"})
            col["stats"] = {"true": int(truthy[s.notna()].sum()), "false": int((~truthy[s.notna()]).sum())}
        else:
            text = non_null.astype(str)
            col["top"] = _top(s)
            col["stats"] = {"avg_length": _num(text.str.len().mean()), "max_length": int(text.str.len().max())}
            if (text != text.str.strip()).any():
                warnings.append("extra_spaces")
            normalized = text.str.strip().str.lower().map(lambda x: re.sub(r"\s+", " ", x))
            if normalized.nunique() < text.nunique():
                warnings.append("inconsistent_spelling")
            if kind == "text" and unique == len(non_null) and len(non_null) > 20:
                warnings.append("likely_id")
    col["warnings"] = warnings
    return col


def profile_dataframe(df: pd.DataFrame) -> dict:
    n_rows, n_cols = df.shape
    columns = [profile_column(c, df[c]) for c in df.columns]
    missing_cells = sum(c["missing"] for c in columns)
    total = n_rows * n_cols
    duplicates = int(df.duplicated().sum()) if n_rows else 0
    return {
        "n_rows": n_rows,
        "n_cols": n_cols,
        "missing_cells": missing_cells,
        "completeness_pct": round(100 * (1 - missing_cells / total), 2) if total else 100.0,
        "duplicate_rows": duplicates,
        "complete_rows": int(df.notna().all(axis=1).sum()) if n_rows else 0,
        "kinds": {k: sum(1 for c in columns if c["kind"] == k) for k in ("numeric", "categorical", "text", "datetime", "boolean", "empty")},
        "issues": sum(len(c["warnings"]) for c in columns) + (1 if duplicates else 0),
        "columns": columns,
    }


def preview_rows(df: pd.DataFrame) -> list[list]:
    """Lignes prêtes pour le JSON : valeurs vides -> None, dates -> texte ISO."""
    out = []
    for row in df.itertuples(index=False, name=None):
        out.append([_cell(v) for v in row])
    return out


def _cell(v):
    if v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float):
        return None if math.isinf(v) else v
    if isinstance(v, (int, bool, str)):
        return v
    return str(v)
