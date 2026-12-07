from django.conf import settings


def verify_google_credential(credential: str) -> dict:
    """Vérifie le jeton d'identité Google (signature, destinataire, expiration).

    Lève ValueError si le jeton est invalide. Isolé dans une fonction pour pouvoir
    être remplacé dans les tests (on ne peut pas joindre Google en test).
    """
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
