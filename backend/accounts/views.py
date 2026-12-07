from django.conf import settings
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import google, verification
from .models import PendingRegistration, User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer

PENDING_KEY = "pending_registration"
BACKEND = "django.contrib.auth.backends.ModelBackend"


def error_response(errors, http_status=status.HTTP_400_BAD_REQUEST, **extra) -> Response:
    """Format d'erreur unique : {"errors": {champ: [{"code", "message"}]}}.

    Le `code` permet au front d'afficher un texte traduit ; `message` sert de repli.
    """
    payload = {}
    for field, details in errors.items():
        payload[field] = [{"code": getattr(d, "code", "invalid"), "message": str(d)} for d in details]
    return Response({"errors": payload, **extra}, status=http_status)


def single_error(code: str, http_status=status.HTTP_400_BAD_REQUEST, **extra) -> Response:
    return Response({"errors": {"non_field_errors": [{"code": code, "message": code}]}, **extra}, status=http_status)


def enforce_csrf(request) -> None:
    """Vérifie le jeton CSRF même pour un visiteur non connecté.

    DRF ne le fait que pour les utilisateurs connectés ; sans ceci, un site tiers
    pourrait connecter la victime à un compte de l'attaquant (« login CSRF »).
    """
    SessionAuthentication().enforce_csrf(request)


def blocked_response(exc: verification.SendBlocked) -> Response:
    return single_error(exc.code, status.HTTP_429_TOO_MANY_REQUESTS, retry_after=exc.retry_after)


def pending_from_session(request) -> PendingRegistration | None:
    raw = request.session.get(PENDING_KEY)
    if not raw:
        return None
    try:
        return PendingRegistration.objects.filter(pk=raw).first()
    except (ValueError, TypeError):  # identifiant mal formé dans la session
        return None


def timing(pending: PendingRegistration) -> dict:
    return {
        "email": pending.email,
        "resend_in": verification.seconds_until_resend(pending),
        "expires_in": max(0, int((pending.expires_at - timezone.now()).total_seconds())),
    }


class CsrfView(APIView):
    """Dépose le cookie CSRF. Le front l'appelle une fois au chargement."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"detail": "ok"})


class RegisterView(APIView):
    """Étape 1 : enregistre une inscription EN ATTENTE et envoie le code par e-mail.

    Aucun compte n'est créé, personne n'est connecté : cela se fait à la vérification.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        enforce_csrf(request)
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(serializer.errors)
        data = serializer.validated_data

        verification.purge_stale()
        # Une nouvelle demande dans le même navigateur remplace la précédente (ex. faute de frappe).
        previous = pending_from_session(request)
        if previous:
            previous.delete()
        request.session.pop(PENDING_KEY, None)

        try:
            verification.check_can_send(data["email"])
        except verification.SendBlocked as exc:
            return blocked_response(exc)

        pending = PendingRegistration(
            email=data["email"],
            password_hash=make_password(data["password"]),
            display_name=data.get("display_name", "").strip(),
            language=data.get("language", "fr"),
        )
        try:
            verification.issue_code(pending)
        except Exception:  # noqa: BLE001 - échec d'envoi (SMTP, réseau…) : rien n'a été enregistré
            return single_error("email_send_failed", status.HTTP_503_SERVICE_UNAVAILABLE)

        request.session[PENDING_KEY] = str(pending.id)
        return Response(timing(pending), status=status.HTTP_202_ACCEPTED)


class PendingView(APIView):
    """Indique si ce navigateur a une inscription en attente (pour la page de saisie du code)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request):
        pending = pending_from_session(request)
        if pending is None:
            return single_error("no_pending", status.HTTP_404_NOT_FOUND)
        return Response(timing(pending))


class VerifyEmailView(APIView):
    """Étape 2 : contrôle le code. S'il est bon, crée le compte et connecte l'utilisateur."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        enforce_csrf(request)
        pending = pending_from_session(request)
        if pending is None:
            return single_error("no_pending")

        code = "".join(ch for ch in str(request.data.get("code", "")) if ch.isdigit())
        if len(code) != 6:
            return single_error("invalid_code", attempts_left=max(0, settings.EMAIL_CODE_MAX_ATTEMPTS - pending.attempts))

        if pending.expires_at <= timezone.now():
            return single_error("code_expired")

        if not verification.code_matches(pending, code):
            pending.attempts += 1
            if pending.attempts >= settings.EMAIL_CODE_MAX_ATTEMPTS:
                # Trop d'essais : on détruit l'inscription, il faut recommencer.
                pending.delete()
                request.session.pop(PENDING_KEY, None)
                return single_error("too_many_attempts")
            pending.save(update_fields=["attempts"])
            return single_error("invalid_code", attempts_left=settings.EMAIL_CODE_MAX_ATTEMPTS - pending.attempts)

        try:
            with transaction.atomic():
                if User.objects.filter(email__iexact=pending.email).exists():
                    raise IntegrityError("email already used")
                user = User(email=pending.email, display_name=pending.display_name, language=pending.language)
                user.password = pending.password_hash  # déjà haché
                user.save()
        except IntegrityError:
            # Quelqu'un a créé ce compte entre-temps (ex. via Google).
            pending.delete()
            request.session.pop(PENDING_KEY, None)
            return error_response({"email": [_unique_error()]})

        pending.delete()
        request.session.pop(PENDING_KEY, None)
        django_login(request._request, user, backend=BACKEND)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


def _unique_error():
    from rest_framework.exceptions import ErrorDetail

    return ErrorDetail("Un compte existe déjà avec cette adresse e-mail.", code="unique")


class ResendCodeView(APIView):
    """Renvoie un nouveau code (l'ancien devient inutilisable)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        enforce_csrf(request)
        pending = pending_from_session(request)
        if pending is None:
            return single_error("no_pending")
        try:
            verification.check_can_send(pending.email, pending)
        except verification.SendBlocked as exc:
            return blocked_response(exc)
        try:
            verification.issue_code(pending)
        except Exception:  # noqa: BLE001
            return single_error("email_send_failed", status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(timing(pending), status=status.HTTP_202_ACCEPTED)


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        enforce_csrf(request)
        serializer = LoginSerializer(data=request.data, context={"request": request})
        if not serializer.is_valid():
            return error_response(serializer.errors)
        user = serializer.validated_data["user"]
        django_login(request._request, user)
        return Response(UserSerializer(user).data)


class GoogleLoginView(APIView):
    """Connexion / inscription avec Google : le front envoie le jeton d'identité reçu de Google.

    Google a déjà vérifié l'adresse e-mail : pas de code à saisir.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        enforce_csrf(request)
        if not settings.GOOGLE_CLIENT_ID:
            return single_error("google_unavailable", status.HTTP_503_SERVICE_UNAVAILABLE)

        credential = request.data.get("credential")
        if not isinstance(credential, str) or not credential:
            return single_error("google_invalid")
        try:
            claims = google.verify_google_credential(credential)
        except ValueError:
            return single_error("google_invalid")

        email = str(claims.get("email", "")).strip().lower()
        sub = str(claims.get("sub", ""))
        if not email or not sub or claims.get("email_verified") is not True:
            return single_error("google_invalid")

        created = False
        user = User.objects.filter(google_sub=sub).first() or User.objects.filter(email__iexact=email).first()
        if user is None:
            language = request.data.get("language")
            user = User.objects.create_user(
                email=email,  # sans mot de passe : la connexion se fait toujours par Google
                display_name=str(claims.get("name", ""))[:80],
                language=language if language in ("fr", "en") else "fr",
                google_sub=sub,
            )
            created = True
        elif not user.google_sub:
            user.google_sub = sub  # compte existant : on le relie à Google (adresse vérifiée par Google)
            user.save(update_fields=["google_sub"])

        if not user.is_active:
            return single_error("account_disabled")

        # Un compte e-mail en attente pour la même adresse n'a plus lieu d'être.
        PendingRegistration.objects.filter(email__iexact=email).delete()
        request.session.pop(PENDING_KEY, None)
        django_login(request._request, user, backend=BACKEND)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        django_logout(request._request)
        return Response({"detail": "ok"})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        if not serializer.is_valid():
            return error_response(serializer.errors)
        serializer.save()
        return Response(serializer.data)
