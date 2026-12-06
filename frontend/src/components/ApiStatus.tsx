import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

type State = "loading" | "ok" | "error";

/** Appelle /api/health/ pour confirmer que le front et le back se parlent. */
export default function ApiStatus() {
  const { t } = useTranslation();
  const [state, setState] = useState<State>("loading");

  const check = useCallback(async () => {
    setState("loading");
    try {
      const res = await fetch("/api/health/", { headers: { Accept: "application/json" } });
      const body = await res.json();
      setState(res.ok && body.status === "ok" ? "ok" : "error");
    } catch {
      setState("error");
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  return (
    <section className="glass api" aria-labelledby="api-title">
      <h2 id="api-title" className="api-title">
        <span className={`dot dot-${state}`} aria-hidden="true" />
        {t("api.title")}
      </h2>
      <p role="status" className="api-msg">
        {t(`api.${state}`)}
      </p>
      {state === "error" && (
        <button type="button" className="btn" onClick={() => void check()}>
          {t("api.retry")}
        </button>
      )}
    </section>
  );
}
