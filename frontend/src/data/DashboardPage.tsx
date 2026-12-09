import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ChartCard } from "./ChartsPanel";
import "./strings";
import type { DashboardInfo, SavedChart } from "./types";
import { apiMessage } from "./util";

export default function DashboardPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const navigate = useNavigate();
  const [dash, setDash] = useState<DashboardInfo | null>(null);
  const [available, setAvailable] = useState<SavedChart[]>([]);
  const [missing, setMissing] = useState(false);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [editingName, setEditingName] = useState(false);
  const [pick, setPick] = useState("");

  const load = useCallback(async () => {
    try {
      const d = await api<DashboardInfo>(`/api/dashboards/${id}/`);
      setDash(d);
      setName(d.name);
      const project = await api<{ datasets?: { id: string; name: string }[] }>(`/api/projects/${d.project}/`);
      const lists = await Promise.all((project.datasets ?? []).map((ds) => api<SavedChart[]>(`/api/datasets/${ds.id}/charts/`).then((l) => l.map((c) => ({ ...c, dataset_name: ds.name })))));
      setAvailable(lists.flat());
    } catch {
      setMissing(true);
    }
  }, [id]);
  useEffect(() => {
    void load();
  }, [load]);

  async function patch(body: Record<string, unknown>) {
    setError("");
    try {
      await api(`/api/dashboards/${id}/`, { method: "PATCH", body });
      await load();
    } catch (e) {
      setError(apiMessage(t, e));
    }
  }
  function move(i: number, delta: number) {
    if (!dash) return;
    const ids = [...dash.chart_ids];
    const j = i + delta;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    void patch({ chart_ids: ids });
  }
  async function remove() {
    if (!dash || !window.confirm(t("data.charts.dash.confirmDelete", { name: dash.name }))) return;
    try {
      await api(`/api/dashboards/${id}/`, { method: "DELETE" });
      navigate(`/app/projects/${dash.project}`, { replace: true });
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
  if (!dash) return <div className="page" aria-busy="true" />;
  const addable = available.filter((c) => !dash.chart_ids.includes(c.id));

  return (
    <div className="page">
      <Link className="crumb" to={`/app/projects/${dash.project}`}>
        ← {t("data.charts.dash.back")}
      </Link>
      <header className="page-head row">
        {editingName ? (
          <form
            className="inline-edit"
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) void patch({ name: name.trim() });
              setEditingName(false);
            }}
          >
            <input aria-label={t("data.charts.dash.name")} value={name} maxLength={120} autoFocus onChange={(e) => setName(e.target.value)} />
            <button className="btn-primary" type="submit">
              {t("data.project.save")}
            </button>
          </form>
        ) : (
          <>
            <h1>{dash.name}</h1>
            <div className="actions">
              <button className="btn" type="button" onClick={() => setEditingName(true)}>
                {t("data.project.rename")}
              </button>
              <button className="btn danger" type="button" onClick={() => void remove()}>
                {t("data.charts.dash.delete")}
              </button>
            </div>
          </>
        )}
      </header>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      {available.length === 0 ? (
        <p className="notice">
          {t("data.charts.dash.noCharts")} <Link to={`/app/projects/${dash.project}`}>{t("data.charts.dash.goFiles")}</Link>
        </p>
      ) : (
        <div className="opts dash-add">
          <label>
            {t("data.charts.dash.add")}
            <select value={pick} onChange={(e) => setPick(e.target.value)} disabled={!addable.length}>
              <option value="">{addable.length ? t("data.charts.dash.addPick") : t("data.charts.dash.allAdded")}</option>
              {addable.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title} — {c.dataset_name}
                </option>
              ))}
            </select>
          </label>
          <button className="btn" type="button" disabled={!pick} onClick={() => { void patch({ chart_ids: [...dash.chart_ids, Number(pick)] }); setPick(""); }}>
            {t("data.charts.dash.add")}
          </button>
        </div>
      )}

      {(dash.charts ?? []).length === 0 && <p className="muted">{t("data.charts.dash.empty")}</p>}
      <div className="chart-grid">
        {(dash.charts ?? []).map((c, i) => (
          <ChartCard
            key={c.id}
            chart={c}
            action={
              <>
                <button className="btn small" type="button" aria-label={t("data.charts.dash.up")} disabled={i === 0} onClick={() => move(i, -1)}>
                  ↑
                </button>
                <button className="btn small" type="button" aria-label={t("data.charts.dash.down")} disabled={i === (dash.charts ?? []).length - 1} onClick={() => move(i, 1)}>
                  ↓
                </button>
                <button className="btn small" type="button" onClick={() => void patch({ chart_ids: dash.chart_ids.filter((x) => x !== c.id) })}>
                  {t("data.charts.dash.remove")}
                </button>
              </>
            }
          />
        ))}
      </div>
    </div>
  );
}
