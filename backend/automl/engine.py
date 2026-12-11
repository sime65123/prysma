"""Moteur AutoML : fonctions pures (tableau pandas -> modèle entraîné, évalué, prêt à prédire).

Étapes : 1) comprendre la cible (régression ou classification), 2) choisir les colonnes utiles,
3) préparer les données (valeurs vides, texte -> colonnes 0/1, dates -> année/mois/jour),
4) comparer plusieurs modèles par validation croisée, 5) évaluer le meilleur sur des lignes jamais vues,
6) mesurer l'importance de chaque colonne, 7) refaire l'entraînement sur toutes les lignes.
"""

import re
import time
import warnings

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import StratifiedKFold, KFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

MIN_ROWS = 30
MAX_CLASSES = 20
MAX_TRAIN_ROWS = 50_000
MAX_FEATURES = 60
TIME_BUDGET_S = 90
ID_NAME = re.compile(r"(^|[_\W])(id|uuid|index|idx|numero|num|ref|reference)($|[_\W])", re.I)


class MlError(Exception):
    def __init__(self, code: str, **extra):
        super().__init__(code)
        self.code = code
        self.extra = extra


def _is_number(s: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s)


def task_of(y: pd.Series) -> str:
    """Régression si la cible est un nombre « continu », classification sinon (texte, oui/non, peu de valeurs entières)."""
    if not _is_number(y):
        return "classification"
    n = y.nunique(dropna=True)
    integer = bool((y.dropna() % 1 == 0).all())
    if n <= 2 or (integer and n <= 10 and n / max(1, y.notna().sum()) < 0.05):
        return "classification"
    return "regression"


def _id_like(name: str, s: pd.Series) -> bool:
    if ID_NAME.search(name):
        return True
    v = s.dropna()
    if _is_number(s) and len(v) > 2:
        d = v.diff().dropna()
        return bool((d == 1).all()) and v.is_monotonic_increasing
    return False


def expand_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Chaque colonne date devient année, mois, jour de la semaine (le modèle ne lit que des nombres)."""
    out = df.copy()
    for c in [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]:
        out[f"{c}__annee"] = df[c].dt.year
        out[f"{c}__mois"] = df[c].dt.month
        out[f"{c}__jour_semaine"] = df[c].dt.dayofweek
        out = out.drop(columns=[c])
    return out


def plan(df: pd.DataFrame, target: str, chosen: list[str] | None = None) -> dict:
    """Ce que Prysma va faire, sans entraîner : type de problème, colonnes utilisées / écartées et pourquoi."""
    if target not in df.columns:
        raise MlError("unknown_column", column=target)
    y = df[target]
    n_missing = int(y.isna().sum())
    rows = int(y.notna().sum())
    if rows < MIN_ROWS:
        raise MlError("not_enough_rows", min=MIN_ROWS, rows=rows)
    if y.nunique(dropna=True) < 2:
        raise MlError("constant_target")
    task = task_of(y)
    classes = None
    if task == "classification":
        counts = y.dropna().astype(str).value_counts()
        if len(counts) > MAX_CLASSES:
            raise MlError("too_many_classes", max=MAX_CLASSES, classes=len(counts))
        if counts.min() < 3:
            raise MlError("class_too_small", value=str(counts.idxmin()))
        classes = [str(c) for c in counts.index]
    used, excluded = [], []
    for c in df.columns:
        if c == target:
            continue
        s = df[c]
        reason = None
        if chosen is not None and c not in chosen:
            reason = "not_chosen"
        elif s.isna().mean() > 0.6:
            reason = "mostly_empty"
        elif s.nunique(dropna=True) < 2:
            reason = "constant"
        elif _id_like(c, s):
            reason = "identifier"
        elif not _is_number(s) and not pd.api.types.is_datetime64_any_dtype(s) and not pd.api.types.is_bool_dtype(s) and s.nunique(dropna=True) > 50 and s.nunique() / max(1, s.notna().sum()) > 0.5:
            reason = "free_text"
        (excluded if reason else used).append({"name": c, "reason": reason} if reason else c)
    if not used:
        raise MlError("no_features")
    if len(used) > MAX_FEATURES:
        for c in used[MAX_FEATURES:]:
            excluded.append({"name": c, "reason": "too_many"})
        used = used[:MAX_FEATURES]
    warnings_ = []
    if rows < 200:
        warnings_.append("small_data")
    if n_missing:
        warnings_.append("target_missing")
    if task == "classification":
        vc = y.dropna().astype(str).value_counts(normalize=True)
        if vc.iloc[0] > 0.8:
            warnings_.append("imbalanced")
    return {"task": task, "rows": rows, "target_missing": n_missing, "features": used, "excluded": excluded, "classes": classes, "warnings": warnings_}


def _preprocessor(X: pd.DataFrame, scale: bool) -> ColumnTransformer:
    num = [c for c in X.columns if _is_number(X[c])]
    cat = [c for c in X.columns if c not in num]
    steps_num = [("imp", SimpleImputer(strategy="median"))] + ([("sc", StandardScaler())] if scale else [])
    parts = []
    if num:
        parts.append(("num", Pipeline(steps_num), num))
    if cat:
        parts.append(("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("oh", OneHotEncoder(handle_unknown="infrequent_if_exist", max_categories=20, sparse_output=False))]), cat))
    return ColumnTransformer(parts, remainder="drop")


def _prep_frame(df: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    X = expand_dates(df[features])
    for c in X.columns:
        if X[c].dtype == bool:
            X[c] = X[c].astype(str)
        elif not _is_number(X[c]):
            X[c] = X[c].astype("object").where(X[c].notna(), np.nan).map(lambda v: v if pd.isna(v) else str(v))
    return X


def candidates(task: str, X: pd.DataFrame, n: int):
    """Modèles essayés, du plus simple au plus puissant."""
    if task == "regression":
        return [
            ("ridge", "linear", Pipeline([("pre", _preprocessor(X, True)), ("m", Ridge(alpha=1.0))])),
            ("forest", "forest", Pipeline([("pre", _preprocessor(X, False)), ("m", RandomForestRegressor(n_estimators=120, min_samples_leaf=2, n_jobs=1, random_state=0))])),
            ("boosting", "boosting", Pipeline([("pre", _preprocessor(X, False)), ("m", HistGradientBoostingRegressor(random_state=0, max_iter=150))])),
        ]
    return [
        ("logistic", "linear", Pipeline([("pre", _preprocessor(X, True)), ("m", LogisticRegression(max_iter=1000))])),
        ("forest", "forest", Pipeline([("pre", _preprocessor(X, False)), ("m", RandomForestClassifier(n_estimators=120, min_samples_leaf=2, n_jobs=1, random_state=0))])),
        ("boosting", "boosting", Pipeline([("pre", _preprocessor(X, False)), ("m", HistGradientBoostingClassifier(random_state=0, max_iter=150))])),
    ]


def _verdict(task: str, score: float, baseline: float) -> str:
    """good / fair / weak : lecture simple de la qualité, comparée à « toujours répondre la moyenne / la classe la plus fréquente »."""
    if task == "regression":
        return "good" if score >= 0.75 else "fair" if score >= 0.4 else "weak"
    gain = (score - baseline) / max(1e-9, 1 - baseline)
    return "good" if score >= 0.85 and gain > 0.3 else "fair" if gain > 0.15 else "weak"


def train(df: pd.DataFrame, target: str, chosen: list[str] | None = None, *, budget_s: float = TIME_BUDGET_S, progress=None) -> tuple[object, dict]:
    """Entraîne, compare, évalue. Renvoie (modèle prêt à prédire, résultats JSON)."""
    p = plan(df, target, chosen)
    task, features = p["task"], p["features"]
    started = time.monotonic()
    data = df[df[target].notna()].copy()
    sampled = len(data) > MAX_TRAIN_ROWS
    if sampled:
        data = data.sample(MAX_TRAIN_ROWS, random_state=0)
    X = _prep_frame(data, features)
    classes = None
    if task == "classification":
        y = data[target].astype(str)
        classes = sorted(y.unique())
    else:
        y = data[target].astype("float64")
    strat = y if task == "classification" else None
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=0, stratify=strat)
    cv = StratifiedKFold(3, shuffle=True, random_state=0) if task == "classification" else KFold(3, shuffle=True, random_state=0)
    scoring = "r2" if task == "regression" else "f1_macro"

    results, fitted = [], {}
    for name, family, pipe in candidates(task, X_tr, len(X_tr)):
        if progress:
            progress(name)
        if results and time.monotonic() - started > budget_s:
            results.append({"name": name, "family": family, "skipped": True})
            continue
        t0 = time.monotonic()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            try:
                scores = cross_val_score(pipe, X_tr, y_tr, cv=cv, scoring=scoring)
                pipe.fit(X_tr, y_tr)
            except Exception:  # un modèle qui échoue ne doit pas faire échouer tout l'entraînement
                results.append({"name": name, "family": family, "failed": True})
                continue
        fitted[name] = pipe
        results.append({"name": name, "family": family, "cv_score": round(float(np.nanmean(scores)), 4), "seconds": round(time.monotonic() - t0, 2)})
    ok = [r for r in results if "cv_score" in r]
    if not ok:
        raise MlError("training_failed")
    best = max(ok, key=lambda r: r["cv_score"])
    best["best"] = True
    model = fitted[best["name"]]

    pred = model.predict(X_te)
    if task == "regression":
        base = DummyRegressor().fit(X_tr, y_tr).predict(X_te)
        metrics = {
            "r2": round(float(r2_score(y_te, pred)), 4),
            "mae": float(mean_absolute_error(y_te, pred)),
            "rmse": float(np.sqrt(mean_squared_error(y_te, pred))),
            "baseline_mae": float(mean_absolute_error(y_te, base)),
            "target_mean": float(y.mean()),
        }
        score, baseline = metrics["r2"], 0.0
        k = min(200, len(y_te))
        idx = np.random.default_rng(0).choice(len(y_te), k, replace=False)
        extra = {"fit": [[float(a), float(b)] for a, b in zip(y_te.to_numpy()[idx], pred[idx])]}
    else:
        base = DummyClassifier(strategy="most_frequent").fit(X_tr, y_tr).predict(X_te)
        metrics = {
            "accuracy": round(float(accuracy_score(y_te, pred)), 4),
            "f1_macro": round(float(f1_score(y_te, pred, average="macro")), 4),
            "baseline_accuracy": round(float(accuracy_score(y_te, base)), 4),
        }
        score, baseline = metrics["accuracy"], metrics["baseline_accuracy"]
        extra = {"confusion": {"labels": classes, "matrix": confusion_matrix(y_te, pred, labels=classes).tolist()}}

    # Importance de chaque colonne d'origine : de combien le résultat se dégrade si on la mélange.
    sub = min(len(X_te), 1500)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        imp = permutation_importance(model, X_te.iloc[:sub], y_te.iloc[:sub], n_repeats=3, random_state=0, scoring=scoring, n_jobs=1)
    raw_imp = {c: max(0.0, float(v)) for c, v in zip(X_te.columns, imp.importances_mean)}
    total = sum(raw_imp.values()) or 1.0
    by_origin: dict[str, float] = {}
    for c, v in raw_imp.items():
        by_origin[c.split("__")[0] if "__" in c and c.split("__")[0] in features else c] = by_origin.get(c.split("__")[0] if "__" in c and c.split("__")[0] in features else c, 0.0) + v
    importance = sorted(({"name": k, "share": round(v / total, 4)} for k, v in by_origin.items()), key=lambda d: -d["share"])

    alerts = list(p["warnings"])
    if importance and importance[0]["share"] > 0.9 and len(features) > 1:
        alerts.append("suspicious_feature")
    if sampled:
        alerts.append("sampled")

    # Réentraînement sur toutes les lignes pour les prédictions futures.
    final = clone(model)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        final.fit(X, y)

    profile = {}
    for c in features:
        s = data[c]
        if _is_number(s):
            profile[c] = {"kind": "number", "min": float(s.min()), "max": float(s.max()), "median": float(s.median())}
        elif pd.api.types.is_datetime64_any_dtype(s):
            profile[c] = {"kind": "date"}
        else:
            vals = s.dropna().astype(str).value_counts().index[:50].tolist()
            profile[c] = {"kind": "category", "values": vals}
    bundle = {"pipeline": final, "features": features, "target": target, "task": task, "classes": classes, "columns": profile, "typical_error": metrics.get("mae")}
    out = {
        "task": task,
        "target": target,
        "rows_used": int(len(data)),
        "features": features,
        "excluded": p["excluded"],
        "models": results,
        "best": best["name"],
        "metrics": metrics,
        "verdict": _verdict(task, score, baseline),
        "importance": importance[:15],
        "alerts": alerts,
        "columns": profile,
        "classes": classes,
        "seconds": round(time.monotonic() - started, 1),
        **extra,
    }
    return bundle, out


def predict(bundle: dict, rows: list[dict]) -> list[dict]:
    """Prédit pour des lignes {colonne: valeur}. Colonnes absentes ou vides : le modèle les complète lui-même."""
    feats = bundle["features"]
    frame = pd.DataFrame([{c: r.get(c) for c in feats} for r in rows], columns=feats)
    for c, meta in bundle["columns"].items():
        if meta["kind"] == "number":
            frame[c] = pd.to_numeric(frame[c], errors="coerce")
        elif meta["kind"] == "date":
            frame[c] = pd.to_datetime(frame[c], errors="coerce")
        else:
            frame[c] = frame[c].astype("object").where(frame[c].notna() & (frame[c].astype(str) != ""), np.nan)
    X = _prep_frame(frame, feats)
    pipe = bundle["pipeline"]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pred = pipe.predict(X)
        proba = pipe.predict_proba(X) if bundle["task"] == "classification" and hasattr(pipe, "predict_proba") else None
    out = []
    for i, v in enumerate(pred):
        item = {"prediction": float(v) if bundle["task"] == "regression" else str(v)}
        if proba is not None:
            classes = [str(c) for c in pipe.classes_]
            ranked = sorted(zip(classes, proba[i]), key=lambda t: -t[1])[:3]
            item["probabilities"] = [{"label": a, "p": round(float(b), 4)} for a, b in ranked]
        out.append(item)
    return out
