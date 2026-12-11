import uuid

from django.db import models
from django.utils import timezone

from datasets.models import Dataset, get_private_storage


def model_path(instance: "MlModel", filename: str) -> str:
    return f"models/{instance.dataset.project.owner_id}/{instance.id}.joblib"


class MlModel(models.Model):
    """Un modèle entraîné sur un jeu de données (tableau nettoyé). Le fichier ne contient que le modèle, jamais les données."""

    PENDING, RUNNING, DONE, FAILED = "pending", "running", "done", "failed"
    STATUSES = [(PENDING, PENDING), (RUNNING, RUNNING), (DONE, DONE), (FAILED, FAILED)]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="ml_models")
    name = models.CharField(max_length=120)
    target = models.CharField(max_length=300)
    chosen_features = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    stage = models.CharField(max_length=40, blank=True)
    error = models.JSONField(null=True, blank=True)
    results = models.JSONField(null=True, blank=True)
    file = models.FileField(storage=get_private_storage, upload_to=model_path, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def delete_file(self):
        if self.file:
            self.file.storage.delete(self.file.name)
            self.file = None
