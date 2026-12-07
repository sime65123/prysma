import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "../auth";
import { ThemeToggle } from "./Toggles";

const LOGOUT_ICON = "M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 8l-4 4 4 4M6 12h10";

function useIdentity() {
  const { user } = useAuth();
  const email = user?.email ?? "";
  const name = user?.display_name?.trim() || email.split("@")[0] || "";
  const initial = (name[0] ?? "?").toUpperCase();
  return { name, email, initial };
}

function LogoutIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d={LOGOUT_ICON} />
    </svg>
  );
}

/** Bloc compte du menu latéral (ordinateur). Réduit, il ne garde que l'avatar et la déconnexion. */
export function SidebarAccount() {
  const { t } = useTranslation();
  const { logout } = useAuth();
  const { name, email, initial } = useIdentity();
  return (
    <div className="account">
      <span className="avatar" aria-hidden="true" title={email}>
        {initial}
      </span>
      <span className="account-text">
        <strong>{name}</strong>
        <small>{email}</small>
      </span>
      <button type="button" className="icon-btn" onClick={() => void logout()} aria-label={t("auth.logout")} title={t("auth.logout")}>
        <LogoutIcon />
      </button>
    </div>
  );
}

/** Menu compte du mobile : avatar dans la barre du haut, panneau avec thème et déconnexion. */
export function MobileAccount() {
  const { t } = useTranslation();
  const { logout } = useAuth();
  const { name, email, initial } = useIdentity();
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (root.current && !root.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        button.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="account-menu" ref={root}>
      <button ref={button} type="button" className="avatar avatar-btn" aria-expanded={open} aria-haspopup="true" aria-label={t("auth.account")} onClick={() => setOpen((o) => !o)}>
        {initial}
      </button>
      {open && (
        <div className="glass popover" role="group" aria-label={t("auth.account")}>
          <div className="popover-id">
            <strong>{name}</strong>
            <small>{email}</small>
          </div>
          <div className="popover-row">
            <span>{t("theme.label")}</span>
            <ThemeToggle />
          </div>
          <button type="button" className="btn popover-logout" onClick={() => void logout()}>
            <LogoutIcon />
            {t("auth.logout")}
          </button>
        </div>
      )}
    </div>
  );
}
