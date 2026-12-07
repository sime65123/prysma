import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;

interface GoogleId {
  initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; ux_mode?: string }) => void;
  renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

let loader: Promise<void> | null = null;
function loadGoogleScript(): Promise<void> {
  if (window.google?.accounts) return Promise.resolve();
  loader ??= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => {
      loader = null;
      reject(new Error("google script"));
    };
    document.head.appendChild(s);
  });
  return loader;
}

/** Bouton « Continuer avec Google ». N'apparaît que si VITE_GOOGLE_CLIENT_ID est défini. */
export default function GoogleButton({ mode, onCredential }: { mode: "login" | "register"; onCredential: (credential: string) => void }) {
  const { t, i18n } = useTranslation();
  const host = useRef<HTMLDivElement>(null);
  const callback = useRef(onCredential);
  callback.current = onCredential;

  useEffect(() => {
    if (!CLIENT_ID) return;
    let cancelled = false;
    loadGoogleScript()
      .then(() => {
        if (cancelled || !host.current || !window.google) return;
        const id = window.google.accounts.id;
        id.initialize({ client_id: CLIENT_ID, callback: (r) => callback.current(r.credential) });
        host.current.innerHTML = "";
        id.renderButton(host.current, {
          type: "standard",
          theme: "outline",
          size: "large",
          shape: "pill",
          text: mode === "login" ? "signin_with" : "signup_with",
          locale: i18n.language,
          width: Math.min(host.current.clientWidth || 320, 400),
        });
      })
      .catch(() => {
        /* script bloqué (réseau, extension) : l'inscription par e-mail reste possible */
      });
    return () => {
      cancelled = true;
    };
  }, [mode, i18n.language]);

  if (!CLIENT_ID) return null;
  return (
    <>
      <div className="google" ref={host} />
      <p className="divider">
        <span>{t("auth.or")}</span>
      </p>
    </>
  );
}
