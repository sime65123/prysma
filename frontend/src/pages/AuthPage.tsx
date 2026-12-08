import { useId, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, type FieldError } from "../api";
import { useAuth } from "../auth";
import Background from "../components/Background";
import Logo from "../components/Logo";
import GoogleButton from "../components/GoogleButton";
import { LangToggle, ThemeToggle } from "../components/Toggles";

type Mode = "login" | "register";
type Errors = Record<string, string[]>;

export default function AuthPage({ mode }: { mode: Mode }) {
  const { t } = useTranslation();
  const { login, register, google } = useAuth();
  const navigate = useNavigate();
  const uid = useId();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors>({});

  const isLogin = mode === "login";

  /** Texte traduit pour un code d'erreur ; le message du serveur sert de repli. */
  const explain = (field: string, e: FieldError) => {
    const specific = `auth.errors.${field}.${e.code}`;
    const generic = `auth.errors.${e.code}`;
    if (t(specific, { defaultValue: "" })) return t(specific);
    return t(generic, { defaultValue: e.message || t("auth.errors.unknown") });
  };

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault();
    setBusy(true);
    setErrors({});
    try {
      if (isLogin) {
        await login(email, password);
        navigate("/app", { replace: true });
      } else {
        const pending = await register({ email, password, display_name: name });
        navigate("/verify", { replace: true, state: { pending } });
      }
    } catch (e) {
      if (e instanceof ApiError && Object.keys(e.errors).length > 0) {
        const next: Errors = {};
        for (const [field, list] of Object.entries(e.errors)) next[field] = list.map((x) => explain(field, x));
        setErrors(next);
      } else if (e instanceof ApiError && e.status === 429) {
        setErrors({ non_field_errors: [t("auth.errors.throttled")] });
      } else if (e instanceof ApiError && e.status === 0) {
        setErrors({ non_field_errors: [t("auth.errors.network")] });
      } else {
        setErrors({ non_field_errors: [t("auth.errors.unknown")] });
      }
    } finally {
      setBusy(false);
    }
  }

  async function onGoogle(credential: string) {
    setErrors({});
    try {
      await google(credential);
      navigate("/app", { replace: true });
    } catch (e) {
      const code = e instanceof ApiError ? e.errors.non_field_errors?.[0]?.code : undefined;
      setErrors({ non_field_errors: [t(`auth.errors.${code ?? "unknown"}`, { defaultValue: t("auth.errors.unknown") })] });
    }
  }

  const fieldErrors = (f: string) => errors[f] ?? [];
  const describedBy = (f: string, extra?: string) => {
    const ids = [fieldErrors(f).length ? `${uid}-${f}-err` : "", extra ?? ""].filter(Boolean).join(" ");
    return ids || undefined;
  };

  return (
    <div className="auth">
      <Background />
      <Link className="auth-back" to="/">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m14 6-6 6 6 6" />
        </svg>
        <span>{t("auth.back")}</span>
      </Link>
      <div className="auth-tools">
        <LangToggle />
        <ThemeToggle />
      </div>

      <main className="glass auth-card">
        <Link className="brand auth-brand" to="/" aria-label="Prysma">
          <Logo size={40} />
          <span className="brand-name">Prysma</span>
        </Link>
        <h1>{isLogin ? t("auth.loginTitle") : t("auth.registerTitle")}</h1>
        <p className="auth-text">{isLogin ? t("auth.loginText") : t("auth.registerText")}</p>

        <GoogleButton mode={mode} onCredential={onGoogle} />

        <form onSubmit={onSubmit} noValidate className="form">
          {fieldErrors("non_field_errors").length > 0 && (
            <p role="alert" className="form-alert">
              {fieldErrors("non_field_errors").join(" ")}
            </p>
          )}

          {!isLogin && (
            <div className="field">
              <label htmlFor={`${uid}-name`}>{t("auth.name")}</label>
              <input id={`${uid}-name`} name="name" type="text" autoComplete="name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
            </div>
          )}

          <div className="field">
            <label htmlFor={`${uid}-email`}>{t("auth.email")}</label>
            <input
              id={`${uid}-email`}
              name="email"
              type="email"
              inputMode="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={fieldErrors("email").length > 0}
              aria-describedby={describedBy("email")}
            />
            {fieldErrors("email").length > 0 && (
              <p id={`${uid}-email-err`} className="field-error">
                {fieldErrors("email").join(" ")}
              </p>
            )}
          </div>

          <div className="field">
            <label htmlFor={`${uid}-password`}>{t("auth.password")}</label>
            <div className="password">
              <input
                id={`${uid}-password`}
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete={isLogin ? "current-password" : "new-password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-invalid={fieldErrors("password").length > 0}
                aria-describedby={describedBy("password", isLogin ? undefined : `${uid}-hint`)}
              />
              <button type="button" className="reveal" onClick={() => setShowPassword((v) => !v)} aria-pressed={showPassword} aria-label={showPassword ? t("auth.hide") : t("auth.show")} title={showPassword ? t("auth.hide") : t("auth.show")}>
                <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
                  <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
                  <circle cx="12" cy="12" r="3" />
                  {showPassword && <path d="M4 4l16 16" />}
                </svg>
              </button>
            </div>
            {!isLogin && (
              <p id={`${uid}-hint`} className="field-hint">
                {t("auth.passwordHint")}
              </p>
            )}
            {fieldErrors("password").length > 0 && (
              <ul id={`${uid}-password-err`} className="field-error list">
                {fieldErrors("password").map((m) => (
                  <li key={m}>{m}</li>
                ))}
              </ul>
            )}
          </div>

          <button type="submit" className="btn-primary" disabled={busy}>
            {busy ? t("auth.working") : isLogin ? t("auth.loginAction") : t("auth.registerAction")}
          </button>
        </form>

        <p className="auth-switch">
          {isLogin ? t("auth.noAccount") : t("auth.haveAccount")}{" "}
          <Link to={isLogin ? "/register" : "/login"}>{isLogin ? t("auth.toRegister") : t("auth.toLogin")}</Link>
        </p>
      </main>
    </div>
  );
}
