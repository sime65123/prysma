import os

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.views import error_response, single_error

from . import combine, profiling, reading
from .clean_views import FrameError, frame_of
from .models import Dataset
from .views import _Err, clean_name, dataset_json, own_project


def owned_in_project(request, project, raw_id) -> Dataset:
    try:
        return Dataset.objects.select_related("project").get(pk=raw_id, project=project, project__owner=request.user)
    except Exception:  # noqa: BLE001 - absent, mal formé ou étranger : même réponse
        raise combine.CombineError("unknown_dataset") from None


def build(request, project):
    """Calcule le résultat demandé (sans rien enregistrer). Renvoie (tableau, rapport, provenance)."""
    kind = request.data.get("kind")
    if kind == "join":
        left = owned_in_project(request, project, request.data.get("left"))
        right = owned_in_project(request, project, request.data.get("right"))
        df, report = combine.join_frames(frame_of(left), frame_of(right), request.data)
        source = {"kind": "join", "left": str(left.id), "right": str(right.id), "left_on": request.data["left_on"], "right_on": request.data["right_on"], "how": request.data["how"]}
        return df, report, source
    if kind == "concat":
        ids = request.data.get("datasets")
        if not isinstance(ids, list) or len(set(map(str, ids))) != len(ids):
            raise combine.CombineError("invalid_datasets")
        datasets = [owned_in_project(request, project, i) for i in ids]
        df, report = combine.concat_frames([frame_of(d) for d in datasets])
        return df, report, {"kind": "concat", "datasets": [str(d.id) for d in datasets]}
    raise combine.CombineError("invalid_kind")


def combine_error(exc: combine.CombineError) -> Response:
    return error_response({"combine": [_Err(exc.code)]}, **exc.extra)


class CombinePreviewView(APIView):
    parser_classes = [JSONParser]

    def post(self, request, pk):
        project = own_project(request, pk)
        try:
            df, report, _ = build(request, project)
        except combine.CombineError as exc:
            return combine_error(exc)
        except FrameError as e:
            return e.response
        return Response({"report": report, "columns": list(df.columns), "rows": profiling.preview_rows(df.head(combine.SAMPLE_ROWS)), "n_rows": len(df), "n_cols": df.shape[1]})


class CombineView(APIView):
    parser_classes = [JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def post(self, request, pk):
        project = own_project(request, pk)
        name = clean_name(request.data.get("name"), "")
        if not name:
            return error_response({"name": [_Err("required")]})
        if project.datasets.count() >= settings.MAX_DATASETS_PER_PROJECT:
            return single_error("dataset_limit", status.HTTP_403_FORBIDDEN)
        try:
            df, report, source = build(request, project)
        except combine.CombineError as exc:
            return combine_error(exc)
        except FrameError as e:
            return e.response
        data = df.to_csv(index=False).encode("utf-8")
        used = Dataset.objects.filter(project__owner=request.user).aggregate(t=Sum("size_bytes"))["t"] or 0
        if len(data) > settings.MAX_UPLOAD_MB * 1024 * 1024 * 5 or used + len(data) > settings.USER_STORAGE_QUOTA_MB * 1024 * 1024:
            return single_error("storage_quota", status.HTTP_403_FORBIDDEN, quota_mb=settings.USER_STORAGE_QUOTA_MB)
        dataset = Dataset(project=project, fmt=Dataset.CSV, name=name, original_name=clean_name(name, "combined", 240) + ".csv", size_bytes=len(data), source=source)
        dataset.file.save("x", ContentFile(data), save=False)
        try:
            loaded = reading.load(dataset.file.path, Dataset.CSV, {"encoding": "utf-8", "delimiter": ","})
            dataset.options = loaded.options
            dataset.n_rows, dataset.n_cols = loaded.df.shape
            dataset.profile = profiling.profile_dataframe(loaded.df)
        except reading.ReadError as exc:
            dataset.delete_file()
            return error_response({"combine": [_Err(exc.code)]})
        except Exception:
            dataset.delete_file()
            raise
        with transaction.atomic():
            dataset.save()
            project.touch()
        return Response({**dataset_json(dataset, with_profile=True), "report": report}, status=status.HTTP_201_CREATED)


_ = os
