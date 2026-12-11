"""Lancement de l'entraînement en arrière-plan (un fil d'exécution) : la requête HTTP répond tout de suite."""

import io
import threading
from datetime import timedelta

import joblib
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import close_old_connections
from django.utils import timezone

from datasets.clean_views import FrameError, frame_of

from . import engine
from .models import MlModel

STALE_AFTER = timedelta(minutes=10)


def run(model_id) -> None:
    """Entraîne un modèle et enregistre le résultat. Ne lève jamais : toute erreur est notée sur le modèle."""
    try:
        m = MlModel.objects.select_related("dataset__project").get(pk=model_id)
        m.status, m.started_at, m.stage = MlModel.RUNNING, timezone.now(), "loading"
        m.save(update_fields=["status", "started_at", "stage"])

        def progress(stage: str) -> None:
            MlModel.objects.filter(pk=m.pk).update(stage=stage)

        try:
            df = frame_of(m.dataset)
            bundle, results = engine.train(df, m.target, m.chosen_features, progress=progress)
        except FrameError:
            return _fail(m, {"code": "file_unavailable"})
        except engine.MlError as e:
            return _fail(m, {"code": e.code, **e.extra})
        buf = io.BytesIO()
        joblib.dump(bundle, buf)
        m.file.save(f"{m.pk}.joblib", ContentFile(buf.getvalue()), save=False)
        m.results, m.status, m.stage, m.error, m.finished_at = results, MlModel.DONE, "", None, timezone.now()
        m.save()
    except Exception:  # noqa: BLE001 — aucune exception ne doit rester silencieuse sans trace sur le modèle
        MlModel.objects.filter(pk=model_id).update(status=MlModel.FAILED, error={"code": "training_failed"}, finished_at=timezone.now())
    finally:
        close_old_connections()


def _fail(m: MlModel, error: dict) -> None:
    m.status, m.error, m.stage, m.finished_at = MlModel.FAILED, error, "", timezone.now()
    m.save(update_fields=["status", "error", "stage", "finished_at"])


def start(model_id) -> None:
    if getattr(settings, "AUTOML_SYNC", False):
        run(model_id)
    else:
        threading.Thread(target=run, args=(model_id,), daemon=True, name=f"automl-{model_id}").start()


def refresh_stale(m: MlModel) -> MlModel:
    """Un entraînement « en cours » depuis trop longtemps (serveur redémarré) est marqué comme interrompu."""
    since = m.started_at or m.created_at
    if m.status in (MlModel.PENDING, MlModel.RUNNING) and timezone.now() - since > STALE_AFTER:
        m.status, m.error, m.finished_at = MlModel.FAILED, {"code": "interrupted"}, timezone.now()
        m.save(update_fields=["status", "error", "finished_at"])
    return m


def load_bundle(m: MlModel) -> dict:
    with m.file.open("rb") as fh:
        return joblib.load(fh)
