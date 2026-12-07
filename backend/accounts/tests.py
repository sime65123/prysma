import re
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from .models import EmailSendLog, PendingRegistration, User

PASSWORD = "Tr0ubador-Quartz-91"
EMAIL = "ada@example.com"


def csrf_client() -> APIClient:
    """Client qui applique la vraie vérification CSRF, comme un navigateur."""
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")
    return client


def csrf(client: APIClient) -> dict:
    # Django renouvelle le jeton à la connexion : on relit toujours le cookie courant.
    return {"HTTP_X_CSRFTOKEN": client.cookies["csrftoken"].value}


def post(client, url, data=None):
    return client.post(url, data or {}, format="json", **csrf(client))


def last_code() -> str:
    match = re.search(r"\b(\d{6})\b", mail.outbox[-1].body)
    assert match, "aucun code à 6 chiffres dans le dernier e-mail"
    return match.group(1)


def codes(response, field="non_field_errors"):
    return [e["code"] for e in response.json()["errors"][field]]


class AuthTestCase(TestCase):
    def setUp(self):
        cache.clear()  # la limitation de débit s'appuie sur le cache
        self.client_ = csrf_client()

    def register(self, client=None, **overrides):
        data = {"email": EMAIL, "password": PASSWORD, "display_name": "Ada", "language": "en"}
        data.update(overrides)
        return post(client or self.client_, "/api/auth/register/", data)

    def verify(self, code, client=None):
        return post(client or self.client_, "/api/auth/verify-email/", {"code": code})

    def signup(self, **overrides):
        """Parcours complet : inscription, lecture du code dans l'e-mail, vérification."""
        self.assertEqual(self.register(**overrides).status_code, 202)
        return self.verify(last_code())


class CsrfTests(AuthTestCase):
    def test_csrf_endpoint_sets_cookie(self):
        self.assertIn("csrftoken", self.client_.cookies)

    def test_state_changing_endpoints_refuse_missing_token(self):
        for url in ("register", "verify-email", "resend-code", "login", "google"):
            response = self.client_.post(f"/api/auth/{url}/", {"email": EMAIL, "password": PASSWORD}, format="json")
            self.assertEqual(response.status_code, 403, url)
        self.assertFalse(User.objects.exists() or PendingRegistration.objects.exists())


class RegisterTests(AuthTestCase):
    def test_register_sends_a_code_and_creates_no_account(self):
        response = self.register()
        self.assertEqual(response.status_code, 202)
        body = response.json()
        self.assertEqual(body["email"], EMAIL)
        self.assertGreater(body["resend_in"], 0)
        self.assertGreater(body["expires_in"], 0)
        self.assertFalse(User.objects.exists())  # pas de compte avant la vérification
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 401)  # pas connecté non plus
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [EMAIL])
        self.assertRegex(last_code(), r"^\d{6}$")

    def test_nothing_sensitive_is_stored_in_clear(self):
        self.register()
        pending = PendingRegistration.objects.get()
        self.assertNotEqual(pending.password_hash, PASSWORD)
        self.assertTrue(pending.password_hash.startswith(("pbkdf2_", "argon2", "bcrypt", "scrypt")))
        self.assertNotIn(last_code(), pending.code_hash)
        self.assertGreaterEqual(len(pending.code_hash), 40)  # empreinte, pas le code

    def test_email_language_follows_the_request(self):
        self.register(language="fr")
        self.assertIn("Votre code Prysma", mail.outbox[-1].subject)
        self.register(email="b@example.com", language="en")
        self.assertIn("Your Prysma code", mail.outbox[-1].subject)

    def test_email_is_lowercased(self):
        self.register(email="  Ada@Example.COM ")
        self.assertEqual(PendingRegistration.objects.get().email, EMAIL)

    def test_existing_account_blocks_registration_case_insensitively(self):
        User.objects.create_user(EMAIL, PASSWORD)
        response = self.register(email="ADA@example.com")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(codes(response, "email"), ["unique"])
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_email_is_rejected(self):
        response = self.register(email="pas-un-email")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(codes(response, "email"), ["invalid"])

    def test_weak_passwords_report_their_reason_as_code(self):
        self.assertIn("password_too_short", codes(self.register(password="a1b2c3"), "password"))
        self.assertIn("password_too_common", codes(self.register(password="password123"), "password"))
        self.assertIn("password_entirely_numeric", codes(self.register(password="8493027561038"), "password"))
        self.assertIn(
            "password_too_similar",
            codes(self.register(email="jonathan.smith@example.com", password="jonathan.smith"), "password"),
        )
        self.assertEqual(len(mail.outbox), 0)

    def test_missing_fields_are_reported(self):
        response = post(self.client_, "/api/auth/register/")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(codes(response, "email"), ["required"])
        self.assertEqual(codes(response, "password"), ["required"])

    def test_email_delivery_failure_saves_nothing(self):
        with mock.patch("accounts.verification.send_verification_email", side_effect=OSError("smtp down")):
            response = self.register()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(codes(response), ["email_send_failed"])
        self.assertFalse(PendingRegistration.objects.exists())
        self.assertFalse(EmailSendLog.objects.exists())

    def test_registering_again_in_the_same_browser_replaces_the_pending_one(self):
        self.register(email="faute@example.com")
        self.register(email=EMAIL)
        self.assertEqual(list(PendingRegistration.objects.values_list("email", flat=True)), [EMAIL])


class VerifyTests(AuthTestCase):
    def test_correct_code_creates_the_account_and_logs_in(self):
        response = self.signup()
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual((body["email"], body["display_name"], body["language"]), (EMAIL, "Ada", "en"))
        self.assertNotIn("password", body)
        user = User.objects.get()
        self.assertTrue(user.check_password(PASSWORD))  # le mot de passe choisi à l'inscription
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 200)
        self.assertFalse(PendingRegistration.objects.exists())

    def test_spaces_in_the_code_are_ignored(self):
        self.register()
        code = last_code()
        self.assertEqual(self.verify(f"{code[:3]} {code[3:]}").status_code, 201)

    def test_wrong_code_counts_down_then_destroys_the_registration(self):
        self.register()
        good = last_code()
        wrong = "000000" if good != "000000" else "111111"
        left = []
        for _ in range(4):
            response = self.verify(wrong)
            self.assertEqual(codes(response), ["invalid_code"])
            left.append(response.json()["attempts_left"])
        self.assertEqual(left, [4, 3, 2, 1])
        last = self.verify(wrong)
        self.assertEqual(codes(last), ["too_many_attempts"])
        self.assertFalse(PendingRegistration.objects.exists())
        # même le bon code ne sert plus : il faut recommencer l'inscription
        self.assertEqual(codes(self.verify(good)), ["no_pending"])
        self.assertFalse(User.objects.exists())

    def test_malformed_code_is_rejected(self):
        self.register()
        for bad in ("", "12", "abcdef", "1234567"):
            self.assertEqual(codes(self.verify(bad)), ["invalid_code"], bad)

    def test_expired_code_is_rejected(self):
        self.register()
        PendingRegistration.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(codes(self.verify(last_code())), ["code_expired"])
        self.assertFalse(User.objects.exists())

    def test_another_browser_cannot_confirm_someone_elses_registration(self):
        """Cas d'attaque : l'attaquant s'inscrit avec l'e-mail de la victime et SON mot de passe.
        La victime reçoit le code, mais ne peut pas l'utiliser depuis son propre navigateur."""
        attacker = csrf_client()
        self.register(client=attacker, password="Mot-de-passe-pirate-77")
        victim = csrf_client()
        response = self.verify(last_code(), client=victim)
        self.assertEqual(codes(response), ["no_pending"])
        self.assertFalse(User.objects.exists())

    def test_victim_registering_herself_is_not_affected_by_the_attacker(self):
        attacker = csrf_client()
        self.register(client=attacker, password="Mot-de-passe-pirate-77")
        # la victime s'inscrit à son tour avec son propre mot de passe, depuis son navigateur
        self.assertEqual(self.register().status_code, 202)
        self.assertEqual(self.verify(last_code()).status_code, 201)
        user = User.objects.get()
        self.assertTrue(user.check_password(PASSWORD))
        self.assertFalse(user.check_password("Mot-de-passe-pirate-77"))
        # le code de l'attaquant ne peut plus rien créer : l'adresse est prise
        response = self.verify("123456", client=attacker)
        self.assertNotEqual(response.status_code, 201)
        self.assertEqual(User.objects.count(), 1)

    def test_account_created_elsewhere_in_the_meantime_wins(self):
        self.register()
        code = last_code()
        User.objects.create_user(EMAIL, "Un-Autre-Mot-De-Passe-5")
        response = self.verify(code)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(codes(response, "email"), ["unique"])
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(PendingRegistration.objects.exists())

    def test_pending_endpoint(self):
        self.assertEqual(self.client_.get("/api/auth/pending/").status_code, 404)
        self.register()
        body = self.client_.get("/api/auth/pending/").json()
        self.assertEqual(body["email"], EMAIL)
        self.assertGreater(body["expires_in"], 0)


class ResendTests(AuthTestCase):
    def test_resend_too_soon_is_refused_with_a_wait_time(self):
        self.register()
        response = post(self.client_, "/api/auth/resend-code/")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(codes(response), ["too_soon"])
        self.assertGreater(response.json()["retry_after"], 0)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(EMAIL_RESEND_SECONDS=0)
    def test_resend_replaces_the_old_code(self):
        self.register()
        first = last_code()
        response = post(self.client_, "/api/auth/resend-code/")
        self.assertEqual(response.status_code, 202)
        second = last_code()
        self.assertEqual(len(mail.outbox), 2)
        if first != second:  # (1 chance sur un million de tomber sur le même code)
            self.assertEqual(codes(self.verify(first)), ["invalid_code"])
        self.assertEqual(self.verify(second).status_code, 201)

    @override_settings(EMAIL_RESEND_SECONDS=0, EMAIL_SENDS_PER_HOUR=3)
    def test_sends_per_address_are_capped_per_hour(self):
        self.register()
        self.assertEqual(post(self.client_, "/api/auth/resend-code/").status_code, 202)
        self.assertEqual(post(self.client_, "/api/auth/resend-code/").status_code, 202)
        blocked = post(self.client_, "/api/auth/resend-code/")
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(codes(blocked), ["email_send_limit"])
        self.assertEqual(len(mail.outbox), 3)

    @override_settings(EMAIL_SENDS_PER_HOUR=2)
    def test_the_cap_follows_the_address_not_the_browser(self):
        """Empêche d'inonder la boîte d'une victime depuis plusieurs navigateurs."""
        self.register(client=csrf_client())
        self.register(client=csrf_client())
        blocked = self.register(client=csrf_client())
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(codes(blocked), ["email_send_limit"])
        self.assertEqual(len(mail.outbox), 2)

    def test_resend_without_pending_registration(self):
        self.assertEqual(codes(post(self.client_, "/api/auth/resend-code/")), ["no_pending"])


@override_settings(GOOGLE_CLIENT_ID="test-client-id")
class GoogleTests(AuthTestCase):
    CLAIMS = {"sub": "google-sub-123", "email": "Grace@Example.com", "email_verified": True, "name": "Grace Hopper"}

    def google(self, claims=None, credential="jeton", **extra):
        with mock.patch("accounts.google.verify_google_credential", return_value=claims or self.CLAIMS):
            return post(self.client_, "/api/auth/google/", {"credential": credential, **extra})

    def test_first_google_login_creates_a_verified_account_without_any_code(self):
        response = self.google(language="en")
        self.assertEqual(response.status_code, 201)
        user = User.objects.get()
        self.assertEqual((user.email, user.display_name, user.language, user.google_sub), ("grace@example.com", "Grace Hopper", "en", "google-sub-123"))
        self.assertFalse(user.has_usable_password())
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 200)

    def test_second_google_login_reuses_the_account(self):
        self.google()
        other = csrf_client()
        with mock.patch("accounts.google.verify_google_credential", return_value=self.CLAIMS):
            response = post(other, "/api/auth/google/", {"credential": "jeton"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_existing_password_account_is_linked(self):
        User.objects.create_user("grace@example.com", PASSWORD)
        self.assertEqual(self.google().status_code, 200)
        user = User.objects.get()
        self.assertEqual(user.google_sub, "google-sub-123")
        self.assertTrue(user.check_password(PASSWORD))  # le mot de passe reste utilisable

    def test_google_only_account_cannot_log_in_with_a_password(self):
        self.google()
        other = csrf_client()
        response = post(other, "/api/auth/login/", {"email": "grace@example.com", "password": PASSWORD})
        self.assertEqual(response.status_code, 400)

    def test_unverified_google_email_is_refused(self):
        response = self.google(claims={**self.CLAIMS, "email_verified": False})
        self.assertEqual(codes(response), ["google_invalid"])
        self.assertFalse(User.objects.exists())

    def test_invalid_token_is_refused(self):
        with mock.patch("accounts.google.verify_google_credential", side_effect=ValueError("bad token")):
            response = post(self.client_, "/api/auth/google/", {"credential": "faux"})
        self.assertEqual(codes(response), ["google_invalid"])
        self.assertFalse(User.objects.exists())

    def test_missing_credential_is_refused(self):
        self.assertEqual(codes(post(self.client_, "/api/auth/google/", {})), ["google_invalid"])

    def test_google_login_clears_a_pending_email_registration_for_the_same_address(self):
        self.register(email="grace@example.com")
        self.google()
        self.assertFalse(PendingRegistration.objects.exists())

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_google_is_unavailable_until_a_client_id_is_configured(self):
        response = post(self.client_, "/api/auth/google/", {"credential": "jeton"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(codes(response), ["google_unavailable"])


class LoginLogoutTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        User.objects.create_user(EMAIL, PASSWORD, display_name="Ada")

    def login(self, email=EMAIL, password=PASSWORD):
        return post(self.client_, "/api/auth/login/", {"email": email, "password": password})

    def test_login_success_then_logout(self):
        response = self.login(email="ADA@example.com")  # la casse ne compte pas
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["email"], EMAIL)
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 200)
        self.assertEqual(post(self.client_, "/api/auth/logout/").status_code, 200)
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 401)

    def test_wrong_password_and_unknown_email_give_the_same_answer(self):
        wrong = self.login(password="Mauvais-mot-de-passe-1")
        unknown = self.login(email="inconnu@example.com")
        self.assertEqual(wrong.status_code, 400)
        self.assertEqual(wrong.json(), unknown.json())
        self.assertEqual(codes(wrong), ["invalid_credentials"])

    def test_inactive_user_cannot_log_in(self):
        User.objects.filter(email=EMAIL).update(is_active=False)
        self.assertEqual(self.login().status_code, 400)

    def test_login_attempts_are_rate_limited(self):
        statuses = [self.login(password=f"Mauvais-{i}-motdepasse").status_code for i in range(12)]
        self.assertEqual(statuses[:10], [400] * 10)
        self.assertEqual(statuses[10:], [429, 429])


class MeTests(AuthTestCase):
    def test_me_requires_login_with_a_401(self):
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 401)

    def test_update_profile(self):
        self.signup()
        response = self.client_.patch("/api/auth/me/", {"display_name": "Ada L.", "language": "fr"}, format="json", **csrf(self.client_))
        self.assertEqual(response.status_code, 200)
        user = User.objects.get()
        self.assertEqual((user.display_name, user.language), ("Ada L.", "fr"))

    def test_email_cannot_be_changed_through_me(self):
        self.signup()
        self.client_.patch("/api/auth/me/", {"email": "pirate@example.com"}, format="json", **csrf(self.client_))
        self.assertEqual(User.objects.get().email, EMAIL)

    def test_invalid_language_is_rejected(self):
        self.signup()
        response = self.client_.patch("/api/auth/me/", {"language": "klingon"}, format="json", **csrf(self.client_))
        self.assertEqual(response.status_code, 400)

    def test_logout_without_csrf_is_refused_when_logged_in(self):
        self.signup()
        self.assertEqual(self.client_.post("/api/auth/logout/", format="json").status_code, 403)
        self.assertEqual(self.client_.get("/api/auth/me/").status_code, 200)

    def test_patch_without_csrf_is_refused(self):
        self.signup()
        self.assertEqual(self.client_.patch("/api/auth/me/", {"display_name": "X"}, format="json").status_code, 403)


class UserModelTests(TestCase):
    def test_create_superuser(self):
        admin = User.objects.create_superuser("root@example.com", PASSWORD)
        self.assertTrue(admin.is_staff and admin.is_superuser)

    def test_email_is_required(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", PASSWORD)

    def test_save_lowercases_email(self):
        user = User(email="  MiXed@Example.com ")
        user.set_password(PASSWORD)
        user.save()
        self.assertEqual(user.email, "mixed@example.com")
