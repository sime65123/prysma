import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";
import i18n from "./i18n";

export interface User {
  id: number;
  email: string;
  display_name: string;
  language: "fr" | "en";
  date_joined: string;
}

/** Inscription en attente du code reçu par e-mail. Les durées sont en secondes. */
export interface Pending {
  email: string;
  resend_in: number;
  expires_in: number;
}

interface AuthValue {
  user: User | null;
  loading: boolean;
  /** Vrai juste après une déconnexion volontaire (pour revenir à la page vitrine). */
  signedOut: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (data: { email: string; password: string; display_name: string }) => Promise<Pending>;
  verifyEmail: (code: string) => Promise<void>;
  google: (credential: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [signedOut, setSignedOut] = useState(false);
  const userRef = useRef<User | null>(null);
  userRef.current = user;

  // Au chargement : y a-t-il déjà une session ouverte ?
  useEffect(() => {
    let cancelled = false;
    api<User>("/api/auth/me/")
      .then((u) => {
        if (cancelled) return;
        setUser(u);
        if (u.language !== i18n.language) void i18n.changeLanguage(u.language);
      })
      .catch(() => {
        /* 401 = pas connecté ; une panne réseau est traitée comme « pas connecté » */
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  // Si l'utilisateur change de langue pendant qu'il est connecté, on mémorise son choix.
  useEffect(() => {
    const onChange = (lng: string) => {
      const current = userRef.current;
      if (!current || (lng !== "fr" && lng !== "en") || current.language === lng) return;
      setUser({ ...current, language: lng });
      api<User>("/api/auth/me/", { method: "PATCH", body: { language: lng } }).catch(() => {
        /* préférence non vitale : on ignore l'échec */
      });
    };
    i18n.on("languageChanged", onChange);
    return () => i18n.off("languageChanged", onChange);
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const u = await api<User>("/api/auth/login/", { method: "POST", body: { email, password } });
    setSignedOut(false);
    setUser(u);
    if (u.language !== i18n.language) void i18n.changeLanguage(u.language);
  }, []);

  const register = useCallback(async (data: { email: string; password: string; display_name: string }) => {
    return api<Pending>("/api/auth/register/", { method: "POST", body: { ...data, language: i18n.language } });
  }, []);

  const signIn = useCallback((u: User) => {
    setSignedOut(false);
    setUser(u);
    if (u.language !== i18n.language) void i18n.changeLanguage(u.language);
  }, []);

  const verifyEmail = useCallback(
    async (code: string) => signIn(await api<User>("/api/auth/verify-email/", { method: "POST", body: { code } })),
    [signIn],
  );

  const google = useCallback(
    async (credential: string) => signIn(await api<User>("/api/auth/google/", { method: "POST", body: { credential, language: i18n.language } })),
    [signIn],
  );

  const logout = useCallback(async () => {
    try {
      await api("/api/auth/logout/", { method: "POST" });
    } catch (e) {
      // Session déjà expirée côté serveur : l'effet voulu (être déconnecté) est atteint.
      if (!(e instanceof ApiError) || e.status !== 401) throw e;
    }
    setSignedOut(true);
    setUser(null);
  }, []);

  const value = useMemo(() => ({ user, loading, signedOut, login, register, verifyEmail, google, logout }), [user, loading, signedOut, login, register, verifyEmail, google, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth doit être utilisé dans <AuthProvider>");
  return ctx;
}
