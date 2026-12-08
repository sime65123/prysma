import os
import re

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Sum
from django.http import Http404
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.views import error_response, single_error

from . import profiling, reading
from .models import Dataset, Project

MAX_PREVIEW_ROWS = 200


def clean_name(raw, default: str, limit: int = 120) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(raw or "")).strip()
    return text[:limit] or default


def project_json(p: Project) -> dict:
    return {
        "id": p.id, "name": p.name, "description": p.description,
        "dataset_count": getattr(p, "dataset_count", None) if hasattr(p, "dataset_count") else p.datasets.count(),
        "created_at": p.created_at, "updated_at": p.updated_at, "last_used_at": p.last_used_at,
    }


def dataset_json(d: Dataset, with_profile: bool = False) -> dict:
    out = {
        "id": str(d.id), "project": d.project_id, "name": d.name, "original_name": d.original_name,
        "fmt": d.fmt, "size_bytes": d.size_bytes, "n_rows": d.n_rows, "n_cols": d.n_cols,
        "sheets": d.sheets, "options": d.options, "source": d.source, "created_at": d.created_at,
        "steps_count": d.steps.count(),
        "issues": (d.profile or {}).get("issues"), "completeness_pct": (d.profile or {}).get("completeness_pct"),
    }
    if with_profile:
        out["profile"] = d.profile
    return out


def own_project(request, pk) -> Project:
    try:
        return Project.objects.get(pk=pk, owner=request.user)
    except (Project.DoesNotExist, ValueError):
        raise Http404 from None


def own_dataset(request, pk) -> Dataset:
    try:
        return Dataset.objects.select_related("project").get(pk=pk, project__owner=request.user)
    except (Dataset.DoesNotExist, ValueError):
        raise Http404 from None


class ProjectListView(APIView):
    def get(self, request):
        qs = Project.objects.filter(owner=request.user).annotate(dataset_count=Count("datasets"))
        return Response([project_json(p) for p in qs])

    def post(self, request):
        name = clean_name(request.data.get("name"), "")
        if not name:
            return error_response({"name": [_Err("required")]})
        if Project.objects.filter(owner=request.user).count() >= settings.MAX_PROJECTS_PER_USER:
            return single_error("project_limit", status.HTTP_403_FORBIDDEN)
        p = Project.objects.create(owner=request.user, name=name, description=clean_name(request.data.get("description"), "", 500))
        return Response(project_json(p), status=status.HTTP_201_CREATED)


class _Err:
    def __init__(self, code):
        self.code = code

    def __str__(self):
        return self.code


class ProjectDetailView(APIView):
    def get(self, request, pk):
        p = own_project(request, pk)
        p.touch()
        data = project_json(p)
        data["datasets"] = [dataset_json(d) for d in p.datasets.all()]
        return Response(data)

    def patch(self, request, pk):
        p = own_project(request, pk)
        if "name" in request.data:
            name = clean_name(request.data.get("name"), "")
            if not name:
                return error_response({"name": [_Err("required")]})
            p.name = name
        if "description" in request.data:
            p.description = clean_name(request.data.get("description"), "", 500)
        p.save()
        return Response(project_json(p))

    def delete(self, request, pk):
        p = own_project(request, pk)
        for d in p.datasets.all():
            d.delete_file()
        p.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _parse_and_store(dataset: Dataset, options: dict | None = None) -> None:
    """Lit le fichier du jeu de données et enregistre ses dimensions et son profil."""
    loaded = reading.load(dataset.file.path, dataset.fmt, options)
    dataset.options = loaded.options
    dataset.sheets = loaded.sheets
    dataset.n_rows, dataset.n_cols = loaded.df.shape
    dataset.profile = profiling.profile_dataframe(loaded.df)


class DatasetListView(APIView):
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    def get_throttles(self):
        # La limite ne concerne que l'envoi de fichiers, pas la consultation.
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, pk):
        p = own_project(request, pk)
        return Response([dataset_json(d) for d in p.datasets.all()])

    def post(self, request, pk):
        project = own_project(request, pk)
        upload = request.FILES.get("file")
        if upload is None:
            return error_response({"file": [_Err("required")]})
        fmt = reading.format_from_name(upload.name)
        if fmt is None:
            return error_response({"file": [_Err("unsupported_format")]})
        if upload.size == 0:
            return error_response({"file": [_Err("empty_file")]})
        if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            return error_response({"file": [_Err("file_too_large")]}, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, max_mb=settings.MAX_UPLOAD_MB)
        if project.datasets.count() >= settings.MAX_DATASETS_PER_PROJECT:
            return single_error("dataset_limit", status.HTTP_403_FORBIDDEN)
        used = Dataset.objects.filter(project__owner=request.user).aggregate(t=Sum("size_bytes"))["t"] or 0
        if used + upload.size > settings.USER_STORAGE_QUOTA_MB * 1024 * 1024:
            return single_error("storage_quota", status.HTTP_403_FORBIDDEN, quota_mb=settings.USER_STORAGE_QUOTA_MB)

        original = os.path.basename(upload.name.replace("\\", "/"))
        dataset = Dataset(project=project, fmt=fmt, original_name=clean_name(original, "file", 255), size_bytes=upload.size)
        dataset.name = clean_name(request.data.get("name"), os.path.splitext(dataset.original_name)[0] or "dataset")
        dataset.file.save("x", upload, save=False)  # le nom réel vient de dataset_path (identifiants seulement)
        try:
            _parse_and_store(dataset)
        except reading.ReadError as exc:
            dataset.delete_file()
            return error_response({"file": [_Err(exc.code)]})
        except Exception:
            dataset.delete_file()
            raise
        with transaction.atomic():
            dataset.save()
            project.touch()
        return Response(dataset_json(dataset, with_profile=True), status=status.HTTP_201_CREATED)


class DatasetDetailView(APIView):
    parser_classes = [JSONParser]

    def get(self, request, pk):
        d = own_dataset(request, pk)
        Dataset.objects.filter(pk=d.pk).update(last_used_at=timezone.now())
        d.project.touch()
        return Response(dataset_json(d, with_profile=True))

    def patch(self, request, pk):
        """Renomme, ou relit le fichier avec une autre feuille / un autre séparateur / un autre encodage."""
        d = own_dataset(request, pk)
        if "name" in request.data:
            name = clean_name(request.data.get("name"), "")
            if not name:
                return error_response({"name": [_Err("required")]})
            d.name = name
        wanted = {k: request.data[k] for k in ("sheet", "delimiter", "encoding") if k in request.data}
        if wanted:
            before = (d.options, d.sheets, d.n_rows, d.n_cols, d.profile)
            try:
                _parse_and_store(d, {**d.options, **wanted})
            except reading.ReadError as exc:
                d.options, d.sheets, d.n_rows, d.n_cols, d.profile = before
                return error_response({"file": [_Err(exc.code)]})
            # Relire autrement change les colonnes : les anciennes étapes n'ont plus de sens.
            d.steps.all().delete()
            d.clean_state = None
        d.save()
        return Response(dataset_json(d, with_profile=True))

    def delete(self, request, pk):
        d = own_dataset(request, pk)
        d.delete_file()
        d.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DatasetPreviewView(APIView):
    def get(self, request, pk):
        d = own_dataset(request, pk)
        try:
            offset = max(0, int(request.query_params.get("offset", 0)))
            limit = min(MAX_PREVIEW_ROWS, max(1, int(request.query_params.get("limit", 50))))
        except ValueError:
            return single_error("invalid_page")
        total = d.n_rows
        if request.query_params.get("cleaned") == "1" and d.steps.exists():
            from .clean_views import FrameError, frame_of

            try:
                df = frame_of(d)
            except FrameError as e:
                return e.response
            total = len(df)
        else:
            try:
                df = reading.load(d.file.path, d.fmt, d.options, nrows=offset + limit).df
            except (reading.ReadError, FileNotFoundError):
                return single_error("file_unavailable", status.HTTP_410_GONE)
        page = df.iloc[offset : offset + limit]
        Dataset.objects.filter(pk=d.pk).update(last_used_at=timezone.now())
        return Response({"columns": list(df.columns), "rows": profiling.preview_rows(page), "offset": offset, "total": total})
