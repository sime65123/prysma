"""Nettoyage guidé : opérations pures sur un tableau pandas, et suggestions tirées du profil.

Chaque opération reçoit (df, params) et renvoie (nouveau_df, résumé). Elle ne modifie jamais
son entrée et refuse (OpError) tout paramètre invalide ou toute opération sans effet.
Une étape enregistrée n'est donc qu'un couple (op, params) : rejouable à l'identique.
"""

import re
import unicodedata
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import profiling

MAX_COLUMNS_PER_STEP = 300


class OpError(Exception):
    """Opération refusée. `code` est traduit côté interface."""

    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _is_text(s: pd.Series) -> bool:
    return not (pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s) or pd.api.types.is_bool_dtype(s))


def _columns(df: pd.DataFrame, params: dict, key: str = "columns", required: bool = True) -> list[str]:
    cols = params.get(key)
    if cols is None and not required:
        return list(df.columns)
    if not isinstance(cols, list) or not cols or len(cols) > MAX_COLUMNS_PER_STEP:
        raise OpError("invalid_params")
    if not all(isinstance(c, str) for c in cols) or len(set(cols)) != len(cols):
        raise OpError("invalid_params")
    unknown = [c for c in cols if c not in df.columns]
    if unknown:
        raise OpError("unknown_column", column=unknown[0])
    return cols


def _one_column(df: pd.DataFrame, params: dict) -> str:
    col = params.get("column")
    if not isinstance(col, str):
        raise OpError("invalid_params")
    if col not in df.columns:
        raise OpError("unknown_column", column=col)
    return col


def _fold(value: str) -> str:
    """Clé de comparaison : minuscules, sans accents, espaces et tirets uniformes (« Yaoundé » = « yaounde »)."""
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", value) if not unicodedata.combining(ch))
    return re.sub(r"[\s_-]+", " ", plain.lower()).strip()


def _changed(before: pd.Series, after: pd.Series) -> int:
    both_na = before.isna() & after.isna()
    return int((~both_na & (before != after)).sum())


def drop_duplicates(df, params):
    out = df.drop_duplicates()
    if len(out) == len(df):
        raise OpError("no_change")
    return out, {"affected": len(df) - len(out)}


def trim_spaces(df, params):
    out, affected = df.copy(), 0
    for c in _columns(df, params):
        if not _is_text(out[c]):
            continue
        s = out[c]
        new = s.where(s.isna(), s.astype(str).str.replace(r"\s+", " ", regex=True).str.strip())
        affected += _changed(s, new)
        out[c] = new
    if not affected:
        raise OpError("no_change")
    return out, {"affected": affected}


def harmonize_spelling(df, params):
    """Regroupe les écritures d'une même valeur (casse, espaces) sous la variante la plus fréquente."""
    out, affected = df.copy(), 0
    for c in _columns(df, params):
        if not _is_text(out[c]):
            continue
        s = out[c]
        text = s.where(s.isna(), s.astype(str).str.replace(r"\s+", " ", regex=True).str.strip())
        key = text.map(lambda v: v if pd.isna(v) else _fold(v))
        counts = text.groupby(key).value_counts()
        canon = {}
        for k, grp in counts.groupby(level=0):
            # variante la plus fréquente ; à égalité, celle qui n'est pas tout en majuscules/minuscules, puis ordre alphabétique (résultat déterministe)
            canon[k] = sorted(grp.droplevel(0).items(), key=lambda kv: (-kv[1], kv[0].isupper() or kv[0].islower(), kv[0]))[0][0]
        new = key.map(canon).where(s.notna())
        affected += _changed(s, new)
        out[c] = new
    if not affected:
        raise OpError("no_change")
    return out, {"affected": affected}


def convert_numbers(df, params):
    out, affected = df.copy(), 0
    for c in _columns(df, params):
        s = out[c]
        if pd.api.types.is_numeric_dtype(s):
            continue
        num = profiling.parse_numbers(s).where(s.notna())
        if (num.isna() & s.notna()).any():
            raise OpError("not_convertible", column=c)
        affected += int(s.notna().sum())
        out[c] = num
    if not affected:
        raise OpError("no_change")
    return out, {"affected": affected}


def convert_dates(df, params):
    dayfirst = bool(params.get("dayfirst", False))
    out, affected, lost = df.copy(), 0, 0
    for c in _columns(df, params):
        s = out[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            continue
        parsed = pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=dayfirst)
        ok = int(parsed.notna().sum())
        if s.notna().sum() == 0 or ok / s.notna().sum() < 0.9:
            raise OpError("not_convertible", column=c)
        lost += int((parsed.isna() & s.notna()).sum())
        affected += ok
        out[c] = parsed
    if not affected:
        raise OpError("no_change")
    return out, {"affected": affected, "lost": lost}


def fill_missing(df, params):
    col = _one_column(df, params)
    strategy = params.get("strategy")
    s = df[col]
    n = int(s.isna().sum())
    if n == 0:
        raise OpError("no_change")
    if s.notna().sum() == 0 and strategy != "constant":
        raise OpError("not_applicable", column=col)
    numeric = pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)
    if strategy in ("mean", "median"):
        if not numeric:
            raise OpError("not_applicable", column=col)
        value = s.mean() if strategy == "mean" else s.median()
        if pd.api.types.is_integer_dtype(s) or (s.dropna() % 1 == 0).all():
            value = round(float(value))
    elif strategy == "mode":
        modes = s.mode(dropna=True)
        if modes.empty:
            raise OpError("not_applicable", column=col)
        value = modes.iloc[0]
    elif strategy == "constant":
        raw = params.get("value")
        if not isinstance(raw, (str, int, float)) or isinstance(raw, bool) or (isinstance(raw, str) and len(raw) > 200):
            raise OpError("invalid_params")
        if numeric:
            try:
                value = float(str(raw).replace(",", "."))
            except ValueError:
                raise OpError("invalid_params") from None
        elif pd.api.types.is_datetime64_any_dtype(s):
            value = pd.to_datetime(raw, errors="coerce")
            if pd.isna(value):
                raise OpError("invalid_params")
        else:
            value = str(raw)
    else:
        raise OpError("invalid_params")
    out = df.copy()
    out[col] = s.fillna(value)
    return out, {"affected": n}


def drop_missing_rows(df, params):
    cols = _columns(df, params, required=False)
    out = df.dropna(subset=cols)
    if len(out) == len(df):
        raise OpError("no_change")
    if out.empty:
        raise OpError("would_empty_table")
    return out, {"affected": len(df) - len(out)}


def drop_columns(df, params):
    cols = _columns(df, params)
    if len(cols) >= df.shape[1]:
        raise OpError("would_empty_table")
    return df.drop(columns=cols), {"affected": len(cols)}


def handle_outliers(df, params):
    col = _one_column(df, params)
    action = params.get("action")
    if action not in ("remove", "clip"):
        raise OpError("invalid_params")
    s = df[col]
    if not pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        raise OpError("not_applicable", column=col)
    q1, q3 = s.quantile(0.25), s.quantile(0.75)
    iqr = q3 - q1
    if not iqr or pd.isna(iqr):
        raise OpError("no_change")
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    mask = (s < lo) | (s > hi)
    n = int(mask.sum())
    if n == 0:
        raise OpError("no_change")
    if action == "remove":
        return df.loc[~mask], {"affected": n}
    out = df.copy()
    clipped = s.clip(lo, hi)
    if pd.api.types.is_integer_dtype(s):
        clipped = clipped.round().astype(s.dtype)
    out[col] = clipped
    return out, {"affected": n}


MAX_REPLACEMENTS = 200


def replace_values(df, params):
    """Remplace des valeurs précises d'une colonne (ex. « yaounde centre » -> « Yaoundé »)."""
    col = _one_column(df, params)
    mapping = params.get("mapping")
    if not isinstance(mapping, dict) or not mapping or len(mapping) > MAX_REPLACEMENTS:
        raise OpError("invalid_params")
    if not all(isinstance(k, str) and isinstance(v, str) and len(v) <= 200 for k, v in mapping.items()):
        raise OpError("invalid_params")
    s = df[col]
    if not _is_text(s):
        raise OpError("not_applicable", column=col)
    text = s.where(s.isna(), s.astype(str))
    new = text.map(lambda v: v if pd.isna(v) else mapping.get(v, v))
    affected = _changed(text, new)
    if not affected:
        raise OpError("no_change")
    out = df.copy()
    out[col] = new
    return out, {"affected": affected}


ARITHMETIC = {"add": "+", "sub": "-", "mul": "×", "div": "÷"}
MAX_NAME = 80


def add_column(df, params):
    """Nouvelle colonne = colonne A (+ - × ÷) colonne B ou nombre. Ex. prix ÷ surface = prix au m²."""
    name, how = params.get("name"), params.get("how")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME or how not in ARITHMETIC:
        raise OpError("invalid_params")
    name = name.strip()
    if name in df.columns:
        raise OpError("name_taken", column=name)
    a = _one_column(df, {"column": params.get("left")})
    for col in (a,):
        if not pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_bool_dtype(df[col]):
            raise OpError("not_applicable", column=col)
    if params.get("right") is not None:
        b = _one_column(df, {"column": params.get("right")})
        if not pd.api.types.is_numeric_dtype(df[b]) or pd.api.types.is_bool_dtype(df[b]):
            raise OpError("not_applicable", column=b)
        right = df[b]
    else:
        value = params.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
            raise OpError("invalid_params")
        right = value
    left = df[a].astype("float64")
    with np.errstate(all="ignore"):
        res = {"add": left + right, "sub": left - right, "mul": left * right, "div": left / right}[how]
    res = res.replace([np.inf, -np.inf], np.nan)  # division par zéro : case vide
    out = df.copy()
    out[name] = res
    return out, {"affected": int(res.notna().sum())}


OPERATIONS = {
    "replace_values": replace_values,
    "add_column": add_column,
    "drop_duplicates": drop_duplicates,
    "trim_spaces": trim_spaces,
    "harmonize_spelling": harmonize_spelling,
    "convert_numbers": convert_numbers,
    "convert_dates": convert_dates,
    "fill_missing": fill_missing,
    "drop_missing_rows": drop_missing_rows,
    "drop_columns": drop_columns,
    "handle_outliers": handle_outliers,
}


def dry_run(df: pd.DataFrame, op: str, params: dict) -> dict:
    """Essaie une opération sans rien enregistrer : combien de lignes changent, et quelques exemples avant/après."""
    if op not in OPERATIONS or not isinstance(params, dict):
        raise OpError("invalid_params")
    out, summary = OPERATIONS[op](df, params)
    examples: list[dict] = []
    if list(out.columns) != list(df.columns):
        examples = [{"column": c} for c in df.columns if c not in out.columns][:5]
        kind = "columns"
    elif len(out) != len(df):
        gone = df.loc[df.index.difference(out.index)].head(5)
        examples = [{"row": [profiling._cell(v) for v in r]} for r in gone.itertuples(index=False, name=None)]
        kind = "rows"
    else:
        kind = "cells"
        for col in df.columns:
            a, b = df[col], out[col]
            diff = ~((a.isna() & b.isna()) | (a == b))
            for i in diff[diff].index[: 5 - len(examples)]:
                examples.append({"column": col, "before": profiling._cell(a[i]), "after": profiling._cell(b[i])})
            if len(examples) >= 5:
                break
    return {**summary, "rows_before": len(df), "rows_after": len(out), "kind": kind, "examples": examples}


def apply_step(df: pd.DataFrame, op: str, params: dict) -> tuple[pd.DataFrame, dict]:
    if op not in OPERATIONS or not isinstance(params, dict):
        raise OpError("invalid_params")
    out, summary = OPERATIONS[op](df, params)
    return out.reset_index(drop=True), summary


@dataclass
class Suggestion:
    id: str
    op: str
    params: dict
    reason: str
    affected: int
    columns: list[str]


def suggest(df: pd.DataFrame, profile: dict) -> list[dict]:
    """Corrections proposées, dans un ordre logique (espaces et écritures avant doublons, etc.).

    Chaque proposition est essayée à blanc : seules celles qui changent réellement quelque chose restent.
    """
    cols = profile["columns"]
    by_warn: dict[str, list[str]] = {}
    for c in cols:
        for w in c["warnings"]:
            by_warn.setdefault(w, []).append(c["name"])

    candidates: list[tuple[str, str, dict, str]] = []  # (id, op, params, raison)
    if by_warn.get("extra_spaces"):
        candidates.append(("trim_spaces", "trim_spaces", {"columns": by_warn["extra_spaces"]}, "extra_spaces"))
    if by_warn.get("inconsistent_spelling"):
        candidates.append(("harmonize_spelling", "harmonize_spelling", {"columns": by_warn["inconsistent_spelling"]}, "inconsistent_spelling"))
    if by_warn.get("numbers_as_text"):
        candidates.append(("convert_numbers", "convert_numbers", {"columns": by_warn["numbers_as_text"]}, "numbers_as_text"))
    if profile["duplicate_rows"]:
        candidates.append(("drop_duplicates", "drop_duplicates", {}, "duplicates"))
    for c in cols:
        if c["missing"] and c["kind"] not in ("empty",) and "high_missing" not in c["warnings"]:
            strategy = "median" if c["kind"] == "numeric" else "mode"
            candidates.append((f"fill_missing:{c['name']}", "fill_missing", {"column": c["name"], "strategy": strategy}, "missing"))
    for c in cols:
        if c["kind"] == "numeric" and "outliers" in c["warnings"]:
            candidates.append((f"handle_outliers:{c['name']}", "handle_outliers", {"column": c["name"], "action": "clip"}, "outliers"))
    for reason in ("empty", "high_missing", "constant"):
        for name in by_warn.get(reason, []):
            candidates.append((f"drop_columns:{name}", "drop_columns", {"columns": [name]}, reason))

    out = []
    for sid, op, params, reason in candidates:
        try:
            _, summary = apply_step(df, op, params)
        except OpError:
            continue
        out.append({"id": sid, "op": op, "params": params, "reason": reason, "affected": summary["affected"], "columns": params.get("columns") or ([params["column"]] if "column" in params else [])})
    return out


def replay(df: pd.DataFrame, steps: list[tuple[str, dict]]) -> tuple[pd.DataFrame, list[dict], list[dict]]:
    """Applique des étapes dans l'ordre. Renvoie (tableau, étapes appliquées, étapes ignorées avec la raison)."""
    applied, skipped = [], []
    for op, params in steps:
        try:
            df, summary = apply_step(df, op, params)
            applied.append({"op": op, "params": params, "summary": summary})
        except OpError as exc:
            skipped.append({"op": op, "params": params, "reason": exc.code, **exc.extra})
    return df, applied, skipped


def profile_of(df: pd.DataFrame) -> dict:
    return profiling.profile_dataframe(df)


_ = (np, re)  # (importations utiles aux évolutions prévues : ré-échantillonnage, regex)
