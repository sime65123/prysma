import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.utils import timezone

# Stockage privé : le dossier n'est jamais exposé par une URL publique.
private_storage = FileSystemStorage(location=str(settings.DATASET_STORAGE_DIR))


def get_private_storage() -> FileSystemStorage:
    """Passé comme fonction au champ : sinon Django écrit le chemin de CETTE machine dans les migrations."""
    return private_storage


def dataset_path(instance: "Dataset", filename: str) -> str:
    """Chemin construit uniquement à partir d'identifiants : le nom envoyé par l'utilisateur n'y entre jamais."""
    ext = "xlsx" if instance.fmt == Dataset.XLSX else "csv"
    return f"{instance.project.owner_id}/{instance.id}.{ext}"


class Project(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    last_used_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-last_used_at", "-id"]

    def __str__(self) -> str:
        return self.name

    def touch(self) -> None:
        Project.objects.filter(pk=self.pk).update(last_used_at=timezone.now())


class Dataset(models.Model):
    CSV, XLSX = "csv", "xlsx"
    FORMATS = [(CSV, "CSV"), (XLSX, "Excel")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=120)
    original_name = models.CharField(max_length=255)
    file = models.FileField(storage=get_private_storage, upload_to=dataset_path, max_length=255)
    fmt = models.CharField(max_length=8, choices=FORMATS)
    size_bytes = models.PositiveBigIntegerField(default=0)
    # Réglages de lecture : {"sheet": "...", "delimiter": ";", "encoding": "utf-8"}
    options = models.JSONField(default=dict, blank=True)
    sheets = models.JSONField(default=list, blank=True)
    n_rows = models.PositiveIntegerField(default=0)
    n_cols = models.PositiveIntegerField(default=0)
    profile = models.JSONField(null=True, blank=True)
    # Profil et suggestions du tableau APRÈS nettoyage (recalculés à chaque changement d'étapes).
    clean_state = models.JSONField(null=True, blank=True)
    # Origine d'un jeu de données créé en combinant d'autres fichiers (jointure ou empilement).
    source = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    def delete_file(self) -> None:
        if self.file:
            self.file.delete(save=False)


class CleaningStep(models.Model):
    """Une étape de nettoyage. L'ordre des étapes est l'historique : le fichier d'origine n'est jamais modifié."""

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField()
    op = models.CharField(max_length=40)
    params = models.JSONField(default=dict)
    summary = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["dataset", "order"], name="unique_step_order")]


class Chart(models.Model):
    """Un graphique enregistré : il ne stocke que sa définition, les données sont recalculées sur le tableau nettoyé."""

    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="charts")
    title = models.CharField(max_length=120)
    spec = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class Dashboard(models.Model):
    """Un tableau de bord : une suite ordonnée de graphiques du même projet."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="dashboards")
    name = models.CharField(max_length=120)
    chart_ids = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
