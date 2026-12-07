from django.conf import settings
from django.core.mail import EmailMultiAlternatives

TEXTS = {
    "fr": {
        "subject": "Votre code Prysma : {code}",
        "intro": "Voici votre code de vérification Prysma :",
        "expires": "Il est valable {minutes} minutes.",
        "ignore": "Si vous n'avez pas demandé ce code, ignorez simplement ce message : aucun compte ne sera créé.",
    },
    "en": {
        "subject": "Your Prysma code: {code}",
        "intro": "Here is your Prysma verification code:",
        "expires": "It is valid for {minutes} minutes.",
        "ignore": "If you did not request this code, just ignore this message: no account will be created.",
    },
}


def send_verification_email(email: str, code: str, language: str) -> None:
    """Envoie le code par e-mail (texte + HTML). Lève une exception si l'envoi échoue."""
    t = TEXTS.get(language, TEXTS["fr"])
    minutes = settings.EMAIL_CODE_TTL_MINUTES
    expires = t["expires"].format(minutes=minutes)

    text = f"{t['intro']}\n\n    {code}\n\n{expires}\n{t['ignore']}\n\nPrysma\n"
    html = f"""\
<div style="font-family:-apple-system,'Segoe UI',Roboto,sans-serif;max-width:480px;margin:0 auto;padding:24px;color:#0f1530">
  <p style="font-size:20px;font-weight:700;margin:0 0 16px">Prysma</p>
  <p style="margin:0 0 12px">{t['intro']}</p>
  <p style="font-size:34px;font-weight:700;letter-spacing:8px;margin:16px 0;padding:16px;background:#eef0fa;border-radius:12px;text-align:center">{code}</p>
  <p style="margin:0 0 8px">{expires}</p>
  <p style="margin:0;color:#4a5170;font-size:14px">{t['ignore']}</p>
</div>"""

    message = EmailMultiAlternatives(t["subject"].format(code=code), text, settings.DEFAULT_FROM_EMAIL, [email])
    message.attach_alternative(html, "text/html")
    message.send(fail_silently=False)
