"""Code de vérification d'e-mail : génération, envoi, contrôle des limites.

Règles (réglables dans settings.py) :
- code à 6 chiffres, valable EMAIL_CODE_TTL_MINUTES minutes ;
- EMAIL_CODE_MAX_ATTEMPTS essais, puis l'inscription en attente est supprimée ;
- au moins EMAIL_RESEND_SECONDS secondes entre deux envois ;
- au plus EMAIL_SENDS_PER_HOUR par heure et EMAIL_SENDS_PER_DAY par jour pour une même adresse
  (empêche d'inonder la boîte d'un tiers et de deviner un code par force brute).
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .emails import send_verification_email
from .models import EmailSendLog, PendingRegistration


class SendBlocked(Exception):
    """Envoi refusé : `code` vaut « too_soon » ou « email_send_limit »."""

    def __init__(self, code: str, retry_after: int):
        super().__init__(code)
        self.code = code
        self.retry_after = max(1, int(retry_after))


def new_code() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def hash_code(pending_id, code: str) -> str:
    # Le code n'est jamais stocké en clair ; il est lié à son inscription.
    return salted_hmac("prysma.email-code", f"{pending_id}:{code}").hexdigest()


def code_matches(pending: PendingRegistration, code: str) -> bool:
    return constant_time_compare(pending.code_hash, hash_code(pending.id, code))


def purge_stale() -> None:
    """Supprime ce qui date de plus de 24 h (inscriptions abandonnées, anciens envois)."""
    limit = timezone.now() - timedelta(days=1)
    PendingRegistration.objects.filter(created_at__lt=limit).delete()
    EmailSendLog.objects.filter(sent_at__lt=limit).delete()


def seconds_until_resend(pending: PendingRegistration) -> int:
    wait = pending.last_sent_at + timedelta(seconds=settings.EMAIL_RESEND_SECONDS) - timezone.now()
    return max(0, int(wait.total_seconds() + 0.999))


def check_can_send(email: str, pending: PendingRegistration | None = None) -> None:
    now = timezone.now()
    if pending is not None:
        wait = seconds_until_resend(pending)
        if wait > 0:
            raise SendBlocked("too_soon", wait)

    logs = EmailSendLog.objects.filter(email=email)
    for window, limit in ((timedelta(hours=1), settings.EMAIL_SENDS_PER_HOUR), (timedelta(days=1), settings.EMAIL_SENDS_PER_DAY)):
        recent = list(logs.filter(sent_at__gte=now - window).order_by("sent_at").values_list("sent_at", flat=True))
        if len(recent) >= limit:
            # Il faudra attendre que le plus ancien envoi de la fenêtre en sorte.
            retry = (recent[len(recent) - limit] + window - now).total_seconds()
            raise SendBlocked("email_send_limit", retry)


def issue_code(pending: PendingRegistration) -> None:
    """Génère un nouveau code, l'envoie, puis enregistre l'inscription en attente.

    L'envoi passe en premier : s'il échoue (exception), rien n'est enregistré
    et le visiteur peut simplement réessayer.
    """
    code = new_code()
    send_verification_email(pending.email, code, pending.language)
    now = timezone.now()
    pending.code_hash = hash_code(pending.id, code)
    pending.expires_at = now + timedelta(minutes=settings.EMAIL_CODE_TTL_MINUTES)
    pending.attempts = 0
    pending.last_sent_at = now
    pending.save()
    EmailSendLog.objects.create(email=pending.email)
