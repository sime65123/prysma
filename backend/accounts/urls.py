from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie

from . import views

urlpatterns = [
    path("csrf/", ensure_csrf_cookie(views.CsrfView.as_view()), name="auth-csrf"),
    path("register/", views.RegisterView.as_view(), name="auth-register"),
    path("pending/", views.PendingView.as_view(), name="auth-pending"),
    path("verify-email/", views.VerifyEmailView.as_view(), name="auth-verify-email"),
    path("resend-code/", views.ResendCodeView.as_view(), name="auth-resend-code"),
    path("login/", views.LoginView.as_view(), name="auth-login"),
    path("google/", views.GoogleLoginView.as_view(), name="auth-google"),
    path("logout/", views.LogoutView.as_view(), name="auth-logout"),
    path("me/", views.MeView.as_view(), name="auth-me"),
]
