import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models


class UserManager(BaseUserManager):
    """Gestionnaire d'utilisateurs : l'adresse e-mail sert d'identifiant."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("L'adresse e-mail est obligatoire.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("Un super-utilisateur doit avoir is_staff et is_superuser à True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Utilisateur de Prysma, identifié par son adresse e-mail.

    Le modèle est personnalisé dès le début : changer de modèle utilisateur
    après coup est très pénible avec Django.
    """

    LANGUAGES = [("fr", "Français"), ("en", "English")]

    username = None
    email = models.EmailField("adresse e-mail", unique=True)
    display_name = models.CharField("nom affiché", max_length=80, blank=True)
    language = models.CharField("langue", max_length=2, choices=LANGUAGES, default="fr")
    # Identifiant stable du compte Google (la valeur « sub » du jeton), si l'utilisateur s'en est servi.
    google_sub = models.CharField(max_length=64, unique=True, null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    def save(self, *args, **kwargs):
        # L'e-mail est comparé sans tenir compte de la casse : on le stocke en minuscules.
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.email


class PendingRegistration(models.Model):
    """Inscription par e-mail en attente de la saisie du code de vérification.

    Le compte (`User`) n'existe pas encore : il n'est créé qu'avec le bon code.
    L'identifiant de cette inscription est gardé dans la session du navigateur
    qui l'a demandée ; seul ce navigateur peut donc la confirmer. Sans cela,
    quelqu'un pourrait s'inscrire avec l'e-mail d'un autre et un mot de passe
    de son choix, et le vrai propriétaire de l'e-mail confirmerait sans le savoir.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(db_index=True)
    password_hash = models.CharField(max_length=256)  # déjà haché, jamais en clair
    display_name = models.CharField(max_length=80, blank=True)
    language = models.CharField(max_length=2, default="fr")
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    last_sent_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Inscription en attente : {self.email}"


class EmailSendLog(models.Model):
    """Trace des e-mails de vérification envoyés, pour plafonner les envois par adresse."""

    email = models.EmailField(db_index=True)
    sent_at = models.DateTimeField(auto_now_add=True, db_index=True)
