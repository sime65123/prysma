from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail

from .models import User


def _password_errors(exc: DjangoValidationError, field: str = "password"):
    """Conserve le code de chaque erreur de mot de passe (ex. password_too_common)
    pour que le front puisse afficher son propre texte traduit."""
    details = []
    for err in exc.error_list:
        message = err.message % err.params if err.params else err.message
        details.append(ErrorDetail(str(message), code=err.code or "invalid"))
    return serializers.ValidationError({field: details})


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "display_name", "language", "date_joined")
        read_only_fields = ("id", "email", "date_joined")


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    display_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    language = serializers.ChoiceField(choices=[c[0] for c in User.LANGUAGES], required=False, default="fr")

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Un compte existe déjà avec cette adresse e-mail.", code="unique")
        return value

    def validate(self, attrs):
        candidate = User(email=attrs["email"], display_name=attrs.get("display_name", ""))
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise _password_errors(exc) from exc
        return attrs


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        request = self.context.get("request")
        user = authenticate(request=request, username=attrs["email"].strip().lower(), password=attrs["password"])
        # Même message pour « e-mail inconnu » et « mot de passe faux » : on ne révèle rien.
        if user is None:
            raise serializers.ValidationError(
                {"non_field_errors": [ErrorDetail("E-mail ou mot de passe incorrect.", code="invalid_credentials")]}
            )
        attrs["user"] = user
        return attrs
