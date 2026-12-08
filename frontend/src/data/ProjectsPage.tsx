import { useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api";
import "./strings";
import type { Project } from "./types";
import { apiMessage, fmtDate } from "./util";

export default function ProjectsPage() {
  const { t } = useTranslation();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Project[]>("/api/projects/")
      .then(setProjects)
      .catch(() => setError(t("data.projects.loadError")));
  }, [t]);

  async function create(ev: FormEvent) {
    ev.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const p = await api<Project>("/api/projects/", { method: "POST", body: { name } });
      setProjects((list) => [p, ...(list ?? [])]);
      setName("");
    } catch (e) {
      setError(apiMessage(t, e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <h1>{t("data.projects.title")}</h1>
        <p>{t("data.projects.text")}</p>
      </header>

      <form className="glass new-project" onSubmit={create}>
        <label htmlFor="np-name" className="sr-only">
          {t("data.projects.new")}
        </label>
        <input id="np-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} placeholder={t("data.projects.placeholder")} autoComplete="off" />
        <button className="btn-primary" type="submit" disabled={busy || !name.trim()}>
          {busy ? t("data.projects.creating") : t("data.projects.create")}
        </button>
      </form>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      {projects && projects.length === 0 && (
        <div className="glass empty">
          <h2>{t("data.projects.emptyTitle")}</h2>
          <p>{t("data.projects.emptyText")}</p>
        </div>
      )}

      <ul className="project-grid">
        {(projects ?? []).map((p) => (
          <li key={p.id}>
            <Link to={`/app/projects/${p.id}`} className="glass project-card">
              <h2>{p.name}</h2>
              {p.description && <p>{p.description}</p>}
              <span className="meta">{t("data.projects.datasets", { count: p.dataset_count })}</span>
              <span className="meta">{t("data.projects.used", { date: fmtDate(p.last_used_at) })}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
