import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";
import { useAuth, type Pending } from "../auth";
import Background from "../components/Background";
import Logo from "../components/Logo";
import { LangToggle, ThemeToggle } from "../components/Toggles";

/** Compte à rebours en secondes, qui s'arrête à 0. */
function useCountdown(start: number) {
  const [left, setLeft] = useState(start);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (left <= 0) return;
    const id = window.setTimeout(() => setLeft((n) => Math.max(0, n - 1)), 1000);
    return () => window.clearTimeout(id);
  }, [left, version]);
  return { left, restart: (n: number) => { setLeft(n); setVersion((v) => v + 1); } };
}

export default function VerifyPage() {
  const location = useLocation();
  const fromRegister = (location.state as { pending?: Pending } | null)?.pending;
  const [pending, setPending] = useState<Pending | null>(fromRegister ?? null);
  const [missing, setMissing] = useState(false);

  // Page rechargée : on redemande au serveur quelle inscription est en attente.
  useEffect(() => {
    if (pending) return;
    api<Pending>("/api/auth/pending/").then(setPending).catch(() => setMissing(true));
  }, [pending]);

  if (missing) return <Navigate to="/register" replace />;
  if (!pending) return null;
  return <VerifyForm pending={pending} />;
}

function VerifyForm({ pending }: { pending: Pending }) {
  const { t } = useTranslation();
  const { verifyEmail } = useAuth();
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const wait = useCountdown(pending.resend_in);
  const submitted = useRef("");

  useEffect(() => input.current?.focus(), []);

  function describe(e: unknown): string {
    if (e instanceof ApiError && e.status === 0) return t("auth.errors.network");
    if (e instanceof ApiError) {
      const first = Object.values(e.errors).flat()[0] as { code: string } | undefined;
      if (first) return t(`auth.errors.${first.code}`, { defaultValue: t("auth.errors.unknown"), count: e.extra.attempts_left, minutes: Math.ceil((e.extra.retry_after ?? 0) / 60) });
    }
    return t("auth.errors.unknown");
  }

  async function submit(value: string) {
    if (busy || value.length !== 6 || submitted.current === value) return;
    submitted.current = value;
    setBusy(true);
    setError("");
    try {
      await verifyEmail(value);
      navigate("/app", { replace: true });
    } catch (e) {
      const code = e instanceof ApiError ? e.errors.non_field_errors?.[0]?.code : undefined;
      if (code === "no_pending" || code === "too_many_attempts") {
        setError(describe(e));
        window.setTimeout(() => navigate("/register", { replace: true }), 2500);
      } else {
        setError(describe(e));
        setCode("");
        submitted.current = "";
        input.current?.focus();
      }
    } finally {
      setBusy(false);
    }
  }

  function onChange(raw: string) {
    const digits = raw.replace(/\D/g, "").slice(0, 6);
    setCode(digits);
    if (digits.length === 6) void submit(digits);
  }

  async function resend() {
    setError("");
    setInfo("");
    try {
      const next = await api<Pending>("/api/auth/resend-code/", { method: "POST" });
      wait.restart(next.resend_in);
      setInfo(t("verify.sent"));
      setCode("");
      submitted.current = "";
      input.current?.focus();
    } catch (e) {
      if (e instanceof ApiError && e.status === 429) {
        if ((e.extra.retry_after ?? 0) > 0 && e.errors.non_field_errors?.[0]?.code === "too_soon") wait.restart(e.extra.retry_after);
      }
      setError(describe(e));
    }
  }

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
        <h1>{t("verify.title")}</h1>
        <p className="auth-text">
          {t("verify.text")} <strong className="mail">{pending.email}</strong>
        </p>

        <form className="form" onSubmit={(e: FormEvent) => { e.preventDefault(); void submit(code); }} noValidate>
          {error && (
            <p role="alert" className="form-alert">
              {error}
            </p>
          )}
          {info && !error && (
            <p role="status" className="form-info">
              {info}
            </p>
          )}
          <div className="field">
            <label htmlFor="code">{t("verify.label")}</label>
            <input
              id="code"
              ref={input}
              className="code-input"
              value={code}
              onChange={(e) => onChange(e.target.value)}
              inputMode="numeric"
              pattern="[0-9]*"
              autoComplete="one-time-code"
              maxLength={7}
              placeholder="······"
              aria-invalid={Boolean(error)}
              disabled={busy}
            />
            <p className="field-hint">{t("verify.hint")}</p>
          </div>
          <button type="submit" className="btn-primary" disabled={busy || code.length !== 6}>
            {busy ? t("auth.working") : t("verify.action")}
          </button>
        </form>

        <p className="auth-switch">
          <button type="button" className="link-btn" onClick={() => void resend()} disabled={wait.left > 0}>
            {wait.left > 0 ? t("verify.resendIn", { count: wait.left }) : t("verify.resend")}
          </button>
        </p>
        <p className="auth-switch">
          {t("verify.wrongEmail")} <Link to="/register">{t("verify.restart")}</Link>
        </p>
      </main>
    </div>
  );
}
