import i18n from "./i18n";

export interface FieldError {
  code: string;
  message: string;
}

/** Erreur renvoyée par l'API : `status` 0 = serveur injoignable. */
export class ApiError extends Error {
  status: number;
  errors: Record<string, FieldError[]>;
  /** Informations en plus du code d'erreur (ex. attempts_left, retry_after). */
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  extra: Record<string, any>;

  constructor(status: number, errors: Record<string, FieldError[]> = {}, message = "", extra: Record<string, any> = {}) { // eslint-disable-line @typescript-eslint/no-explicit-any
    super(message || `API error ${status}`);
    this.status = status;
    this.errors = errors;
    this.extra = extra;
  }
}

function readCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

async function fetchCsrf(): Promise<void> {
  await fetch("/api/auth/csrf/", { credentials: "same-origin" });
}

interface Options {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown; // objet JSON, ou FormData pour envoyer un fichier
}

/**
 * Appel JSON vers l'API Django. L'authentification passe par un cookie de
 * session HttpOnly (invisible pour le JavaScript) ; les requêtes qui modifient
 * quelque chose envoient en plus le jeton CSRF dans un en-tête.
 */
export async function api<T>(path: string, { method = "GET", body }: Options = {}, retried = false): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", "Accept-Language": i18n.language };
  if (method !== "GET") {
    if (!readCookie("csrftoken")) await fetchCsrf();
    const token = readCookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json"; // pour FormData, le navigateur fixe lui-même le type

  let res: Response;
  try {
    res = await fetch(path, { method, headers, credentials: "same-origin", body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, {}, "network");
  }

  const data = await res.json().catch(() => null);
  if (res.ok) return data as T;

  // Jeton CSRF périmé (ex. cookie effacé) : on en redemande un et on réessaie une fois.
  if (res.status === 403 && !retried && typeof data?.detail === "string" && data.detail.includes("CSRF")) {
    await fetchCsrf();
    return api<T>(path, { method, body }, true);
  }
  const extra: Record<string, number | string> = {};
  for (const [k, v] of Object.entries(data ?? {})) if (typeof v === "number" || (typeof v === "string" && k !== "detail")) extra[k] = v;
  throw new ApiError(res.status, data?.errors ?? {}, data?.detail ?? "", extra);
}
