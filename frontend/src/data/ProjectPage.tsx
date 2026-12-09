import { useCallback, useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import "./strings";
import type { DashboardInfo, Dataset, DatasetSummary, Project } from "./types";
import { apiMessage, fmtBytes, fmtNumber } from "./util";

const MAX_MB = 20; // doit rester aligné sur MAX_UPLOAD_MB du back-end (le serveur reste juge)

export default function ProjectPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [project, setProject] = useState<Project | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [missing, setMissing] = useState(false);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [over, setOver] = useState(false);
  const [dashboards, setDashboards] = useState<DashboardInfo[]>([]);
  const [dashName, setDashName] = useState("");
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api<Project>(`/api/projects/${id}/`)
      .then((p) => {
        setProject(p);
        setTitle(p.name);
        setDatasets(p.datasets ?? []);
      })
      .catch(() => setMissing(true));
  }, [id]);

  useEffect(() => {
    api<DashboardInfo[]>(`/api/projects/${id}/dashboards/`).then(setDashboards).catch(() => undefined);
  }, [id]);

  async function createDashboard(ev: FormEvent) {
    ev.preventDefault();
    try {
      const d = await api<DashboardInfo>(`/api/projects/${id}/dashboards/`, { method: "POST", body: { name: dashName, chart_ids: [] } });
      navigate(`/app/dashboards/${d.id}`);
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }

  const send = useCallback(
    async (files: FileList | File[]) => {
      setError("");
      for (const file of Array.from(files)) {
        if (file.size > MAX_MB * 1024 * 1024) {
          setError(t("data.errors.file_too_large", { max_mb: MAX_MB }));
          continue;
        }
        setUploading(file.name);
        try {
          const form = new FormData();
          form.append("file", file);
          const d = await api<Dataset>(`/api/projects/${id}/datasets/`, { method: "POST", body: form });
          setDatasets((list) => [d, ...list]);
        } catch (e) {
          setError(`${file.name} : ${apiMessage(t, e)}`);
        }
      }
      setUploading(null);
    },
    [id, t],
  );

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    if (e.dataTransfer.files.length) void send(e.dataTransfer.files);
  }

  async function rename(ev: FormEvent) {
    ev.preventDefault();
    try {
      const p = await api<Project>(`/api/projects/${id}/`, { method: "PATCH", body: { name: title } });
      setProject((old) => (old ? { ...old, name: p.name } : old));
      setEditing(false);
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }

  async function remove() {
    if (!window.confirm(t("data.project.deleteConfirm"))) return;
    try {
      await api(`/api/projects/${id}/`, { method: "DELETE" });
      navigate("/app/projects", { replace: true });
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }

  if (missing)
    return (
      <div className="page">
        <div className="glass empty">
          <p>{t("data.project.notFound")}</p>
          <Link to="/app/projects">{t("data.project.all")}</Link>
        </div>
      </div>
    );
  if (!project) return <div className="page" aria-busy="true" />;

  return (
    <div className="page">
      <Link className="crumb" to="/app/projects">
        ← {t("data.project.all")}
      </Link>
      <header className="page-head row">
        {editing ? (
          <form className="inline-edit" onSubmit={rename}>
            <input aria-label={t("data.project.rename")} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} autoFocus />
            <button className="btn-primary" type="submit" disabled={!title.trim()}>
              {t("data.project.save")}
            </button>
            <button className="btn" type="button" onClick={() => { setEditing(false); setTitle(project.name); }}>
              {t("data.project.cancel")}
            </button>
          </form>
        ) : (
          <>
            <h1>{project.name}</h1>
            <div className="actions">
              <button className="btn" type="button" onClick={() => setEditing(true)}>
                {t("data.project.rename")}
              </button>
              <button className="btn danger" type="button" onClick={() => void remove()}>
                {t("data.project.delete")}
              </button>
            </div>
          </>
        )}
      </header>

      <div
        className={`glass dropzone ${over ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 16V4m0 0-4 4m4-4 4 4M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
        </svg>
        {uploading ? (
          <p role="status" className="drop-title">
            {t("data.project.analyzing", { name: uploading })}
          </p>
        ) : (
          <>
            <p className="drop-title">{t("data.project.dropTitle")}</p>
            <p className="muted">{t("data.project.or")}</p>
            <button type="button" className="btn-primary" onClick={() => input.current?.click()}>
              {t("data.project.choose")}
            </button>
            <p className="muted">{t("data.project.hint", { mb: MAX_MB })}</p>
          </>
        )}
        <input ref={input} type="file" hidden multiple accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => { if (e.target.files?.length) void send(e.target.files); e.target.value = ""; }} />
      </div>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      <div className="section-row">
        <h2 className="section-h">{t("data.project.datasets")}</h2>
        {datasets.length >= 2 && (
          <Link className="btn" to={`/app/projects/${id}/combine`}>
            {t("data.combine.open")}
          </Link>
        )}
      </div>
      {datasets.length === 0 && !uploading && <p className="muted">{t("data.project.noDatasets")}</p>}
      <ul className="dataset-list">
        {datasets.map((d) => (
          <li key={d.id}>
            <Link className="glass dataset-card" to={`/app/datasets/${d.id}`}>
              <span className={`fmt fmt-${d.fmt}`}>{d.fmt === "csv" ? "CSV" : "XLSX"}</span>
              <span className="ds-main">
                <strong>
                  {d.name}
                  {d.source && <span className="src-tag">{t(`data.combine.source.${d.source.kind}`)}</span>}
                </strong>
                <small>
                  {fmtNumber(d.n_rows, 0)} {t("data.project.rows")} · {d.n_cols} {t("data.project.cols")} · {fmtBytes(d.size_bytes)}
                  {d.completeness_pct != null && ` · ${fmtNumber(d.completeness_pct, 1)} % ${t("data.project.complete")}`}
                </small>
              </span>
              {d.issues !== undefined && d.issues !== null && (
                <span className={`badge-issues ${d.issues ? "warn" : "ok"}`}>{d.issues ? t("data.project.issues", { count: d.issues }) : t("data.project.clean")}</span>
              )}
            </Link>
          </li>
        ))}
      </ul>

      <h2 className="section-h">{t("data.charts.dash.title")}</h2>
      <p className="muted">{t("data.charts.dash.help")}</p>
      {dashboards.length === 0 && <p className="muted">{t("data.charts.dash.none")}</p>}
      <ul className="dataset-list">
        {dashboards.map((d) => (
          <li key={d.id}>
            <Link className="glass dataset-card" to={`/app/dashboards/${d.id}`}>
              <span className="fmt fmt-dash">▦</span>
              <span className="ds-main">
                <strong>{d.name}</strong>
                <small>{t("data.charts.dash.count", { count: d.chart_ids.length })}</small>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {datasets.length > 0 && (
        <form className="inline-edit" onSubmit={createDashboard}>
          <input aria-label={t("data.charts.dash.name")} placeholder={t("data.charts.dash.name")} value={dashName} maxLength={120} onChange={(e) => setDashName(e.target.value)} />
          <button className="btn" type="submit" disabled={!dashName.trim()}>
            {t("data.charts.dash.new")}
          </button>
        </form>
      )}
    </div>
  );
}

