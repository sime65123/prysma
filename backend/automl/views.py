import io

import pandas as pd
from django.conf import settings
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.views import error_response, single_error
from datasets.clean_views import FrameError, _safe_csv, frame_of
from datasets.views import _Err, clean_name, own_dataset

from . import engine, training
from .models import MlModel

MAX_PREDICT_ROWS = 200
MAX_FILE_ROWS = 5000
MAX_FILE_BYTES = 5 * 1024 * 1024


def own_model(request, pk) -> MlModel:
    try:
        m = MlModel.objects.select_related("dataset__project").get(pk=pk, dataset__project__owner=request.user)
    except (MlModel.DoesNotExist, ValueError):
        raise Http404 from None
    return training.refresh_stale(m)


def model_json(m: MlModel, full: bool = False) -> dict:
    r = m.results or {}
    out = {
        "id": str(m.id), "dataset": str(m.dataset_id), "name": m.name, "target": m.target, "status": m.status, "stage": m.stage,
        "error": m.error, "created_at": m.created_at, "finished_at": m.finished_at,
        "task": r.get("task"), "verdict": r.get("verdict"), "best": r.get("best"), "metrics": r.get("metrics"),
    }
    if full:
        out.update({k: r.get(k) for k in ("rows_used", "features", "excluded", "models", "importance", "alerts", "columns", "classes", "fit", "confusion", "seconds")})
        out["chosen_features"] = m.chosen_features
    return out


def ml_error(exc: engine.MlError) -> Response:
    return error_response({"model": [_Err(exc.code)]}, **exc.extra)


class PlanView(APIView):
    """Ce que Prysma comprend de la cible choisie, avant d'entraîner (rapide)."""

    parser_classes = [JSONParser]

    def post(self, request, pk):
        d = own_dataset(request, pk)
        target = request.data.get("target")
        features = request.data.get("features")
        if not isinstance(target, str) or (features is not None and (not isinstance(features, list) or not all(isinstance(f, str) for f in features))):
            return error_response({"model": [_Err("invalid_params")]})
        try:
            return Response(engine.plan(frame_of(d), target, features))
        except engine.MlError as e:
            return ml_error(e)
        except FrameError as e:
            return e.response


class ModelListView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "train"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, pk):
        d = own_dataset(request, pk)
        return Response([model_json(training.refresh_stale(m)) for m in d.ml_models.all()])

    def post(self, request, pk):
        d = own_dataset(request, pk)
        target = request.data.get("target")
        features = request.data.get("features")
        if not isinstance(target, str) or (features is not None and (not isinstance(features, list) or not all(isinstance(f, str) for f in features))):
            return error_response({"model": [_Err("invalid_params")]})
        if d.ml_models.count() >= settings.MAX_MODELS_PER_DATASET:
            return single_error("model_limit", status.HTTP_403_FORBIDDEN, max=settings.MAX_MODELS_PER_DATASET)
        if d.ml_models.filter(status__in=[MlModel.PENDING, MlModel.RUNNING]).exists():
            return single_error("training_in_progress", status.HTTP_409_CONFLICT)
        try:  # on refuse tout de suite une cible impossible, sans lancer d'entraînement
            engine.plan(frame_of(d), target, features)
        except engine.MlError as e:
            return ml_error(e)
        except FrameError as e:
            return e.response
        m = MlModel.objects.create(dataset=d, name=clean_name(request.data.get("name"), f"{target} — modèle"), target=target, chosen_features=features)
        d.last_used_at = timezone.now()
        d.save(update_fields=["last_used_at"])
        training.start(m.id)
        m.refresh_from_db()
        return Response(model_json(m, full=True), status=status.HTTP_202_ACCEPTED)


class ModelDetailView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        return Response(model_json(own_model(request, pk), full=True))

    def patch(self, request, pk):
        m = own_model(request, pk)
        name = clean_name(request.data.get("name"), "")
        if not name:
            return error_response({"name": [_Err("required")]})
        m.name = name
        m.save(update_fields=["name"])
        return Response(model_json(m, full=True))

    def delete(self, request, pk):
        m = own_model(request, pk)
        m.delete_file()
        m.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _ready(m: MlModel):
    if m.status != MlModel.DONE or not m.file:
        return single_error("model_not_ready", status.HTTP_409_CONFLICT)
    return None


class PredictView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, pk):
        m = own_model(request, pk)
        if (bad := _ready(m)) is not None:
            return bad
        rows = request.data.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_PREDICT_ROWS or not all(isinstance(r, dict) for r in rows):
            return error_response({"rows": [_Err("invalid")]}, max=MAX_PREDICT_ROWS)
        if any(not isinstance(v, (str, int, float, type(None))) or isinstance(v, bool) for r in rows for v in r.values()):
            return error_response({"rows": [_Err("invalid")]})
        m.last_used_at = timezone.now()
        m.save(update_fields=["last_used_at"])
        return Response({"predictions": engine.predict(training.load_bundle(m), rows)})


class PredictFileView(APIView):
    """Prédit pour toutes les lignes d'un fichier CSV/Excel et renvoie le même tableau avec une colonne de prédiction."""

    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def post(self, request, pk):
        m = own_model(request, pk)
        if (bad := _ready(m)) is not None:
            return bad
        f = request.FILES.get("file")
        if f is None or f.size > MAX_FILE_BYTES:
            return error_response({"file": [_Err("invalid")]}, max_mb=MAX_FILE_BYTES // 1024 // 1024)
        raw = f.read()
        try:
            if f.name.lower().endswith((".xlsx", ".xlsm")):
                df = pd.read_excel(io.BytesIO(raw), nrows=MAX_FILE_ROWS + 1)
            else:
                df = pd.read_csv(io.BytesIO(raw), sep=None, engine="python", nrows=MAX_FILE_ROWS + 1, encoding_errors="replace")
        except Exception:  # noqa: BLE001
            return error_response({"file": [_Err("invalid_file")]})
        if len(df) == 0:
            return error_response({"file": [_Err("empty_file")]})
        if len(df) > MAX_FILE_ROWS:
            return error_response({"file": [_Err("too_many_rows")]}, max_rows=MAX_FILE_ROWS)
        bundle = training.load_bundle(m)
        missing = [c for c in bundle["features"] if c not in df.columns]
        if len(missing) == len(bundle["features"]):
            return error_response({"file": [_Err("no_matching_columns")]}, columns=bundle["features"])
        records = df.where(df.notna(), None).to_dict("records")
        preds = engine.predict(bundle, [{str(k): (v if isinstance(v, (str, int, float)) else (None if v is None else str(v))) for k, v in r.items()} for r in records])
        out = df.copy()
        name = f"prediction_{bundle['target']}"
        out[name] = [p["prediction"] for p in preds]
        body = _safe_csv(out).to_csv(index=False).encode("utf-8-sig")
        resp = HttpResponse(body, content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{slugify(m.name) or "predictions"}.csv"'
        resp["X-Missing-Columns"] = ",".join(missing)[:500].encode("ascii", "ignore").decode()
        return resp
