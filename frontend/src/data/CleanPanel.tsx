import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api";
import type { CleanState, ColumnProfile, DatasetSummary, DryRun, Step, Suggestion } from "./types";
import { apiMessage, fmtNumber } from "./util";

type Op = { op: string; params: Record<string, unknown> };

const MANUAL_OPS = ["trim_spaces", "harmonize_spelling", "convert_numbers", "convert_dates", "fill_missing", "handle_outliers", "drop_missing_rows", "drop_duplicates", "drop_columns", "replace_values", "add_column"] as const;
const MULTI = new Set(["trim_spaces", "harmonize_spelling", "convert_numbers", "convert_dates", "drop_columns"]);
const SINGLE = new Set(["fill_missing", "handle_outliers", "replace_values"]);

function cellText(v: unknown): string {
  return v === null || v === undefined ? "∅" : String(v);
}

/** Effet d'une correction : exemples avant / après, ou lignes / colonnes qui disparaîtraient. */
function Effect({ r }: { r: DryRun }) {
  const { t } = useTranslation();
  return (
    <div className="effect" aria-live="polite">
      {r.rows_before !== r.rows_after && <p className="effect-line">{t("data.clean.rowsChange", { before: fmtNumber(r.rows_before, 0), after: fmtNumber(r.rows_after, 0) })}</p>}
      {r.kind === "cells" && (
        <table className="effect-table">
          <thead>
            <tr>
              <th>{t("data.clean.manualColumn")}</th>
              <th>{t("data.clean.before")}</th>
              <th>{t("data.clean.after")}</th>
            </tr>
          </thead>
          <tbody>
            {r.examples.map((e, i) => (
              <tr key={i}>
                <td>{e.column}</td>
                <td className="before">{cellText(e.before)}</td>
                <td className="after">{cellText(e.after)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {r.kind === "rows" && (
        <>
          <p className="effect-line">{t("data.clean.willRemove")}</p>
          <ul className="effect-rows">
            {r.examples.map((e, i) => (
              <li key={i}>{(e.row ?? []).map(cellText).join(" · ")}</li>
            ))}
          </ul>
        </>
      )}
      {r.kind === "columns" && (
        <>
          <p className="effect-line">{t("data.clean.willDropCols")}</p>
          <ul className="chips">
            {r.examples.map((e) => (
              <li key={e.column}>{e.column}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

function unit(op: string, params: Record<string, unknown>): "rows" | "values" | "columns" {
  if (op === "drop_duplicates" || op === "drop_missing_rows" || (op === "handle_outliers" && params.action === "remove")) return "rows";
  if (op === "drop_columns") return "columns";
  return "values";
}

/** Bouton « Voir l'effet » + « Appliquer » partagé par les suggestions et le formulaire manuel. */
function useRunner(id: string, onState: (s: CleanState) => void) {
  const { t } = useTranslation();
  const [effect, setEffect] = useState<DryRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function see(o: Op) {
    setError("");
    try {
      setEffect(await api<DryRun>(`/api/datasets/${id}/clean/dry-run/`, { method: "POST", body: o }));
    } catch (e) {
      setEffect(null);
      setError(apiMessage(t, e));
    }
  }
  async function apply(o: Op) {
    setBusy(true);
    setError("");
    try {
      onState(await api<CleanState>(`/api/datasets/${id}/clean/steps/`, { method: "POST", body: o }));
      setEffect(null);
    } catch (e) {
      setError(apiMessage(t, e));
    } finally {
      setBusy(false);
    }
  }
  return { effect, busy, error, see, apply, hide: () => setEffect(null) };
}

function SuggestionCard({ s, id, onState }: { s: Suggestion; id: string; onState: (s: CleanState) => void }) {
  const { t } = useTranslation();
  const run = useRunner(id, onState);
  const key = s.reason === "missing" ? `missing_${s.params.strategy === "median" ? "median" : "mode"}` : s.reason;
  const txt = t(`data.clean.reasons.${key}`, { returnObjects: true, defaultValue: [s.op, ""] }) as string[];
  const u = unit(s.op, s.params);
  return (
    <li className="glass sugg">
      <h4>{txt[0]}</h4>
      <p>{txt[1]}</p>
      <ul className="chips">
        {s.columns.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <p className="muted">{t(`data.clean.concerned_${u}`, { count: s.affected })}</p>
      {run.error && (
        <p role="alert" className="form-alert">
          {run.error}
        </p>
      )}
      {run.effect && <Effect r={run.effect} />}
      <div className="actions">
        <button className="btn" type="button" onClick={() => (run.effect ? run.hide() : void run.see({ op: s.op, params: s.params }))}>
          {run.effect ? t("data.clean.hide") : t("data.clean.see")}
        </button>
        <button className="btn-primary" type="button" disabled={run.busy} onClick={() => void run.apply({ op: s.op, params: s.params })}>
          {run.busy ? t("data.clean.applying") : t("data.clean.apply")}
        </button>
      </div>
    </li>
  );
}

function ManualForm({ id, columns, onState }: { id: string; columns: ColumnProfile[]; onState: (s: CleanState) => void }) {
  const { t } = useTranslation();
  const run = useRunner(id, onState);
  const [op, setOp] = useState<(typeof MANUAL_OPS)[number]>("trim_spaces");
  const [picked, setPicked] = useState<string[]>([]);
  const [column, setColumn] = useState("");
  const [strategy, setStrategy] = useState("median");
  const [value, setValue] = useState("");
  const [action, setAction] = useState("clip");
  const [dayfirst, setDayfirst] = useState(false);
  const [local, setLocal] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [newName, setNewName] = useState("");
  const [how, setHow] = useState("div");
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");

  const names = columns.map((c) => c.name);
  useEffect(() => {
    setPicked((p) => p.filter((n) => names.includes(n)));
    setColumn((c) => (names.includes(c) ? c : names[0] ?? ""));
    setLeft((c) => (names.includes(c) ? c : names[0] ?? ""));
    setRight((c) => (names.includes(c) ? c : names[1] ?? names[0] ?? ""));
  }, [names.join("\u0000")]); // eslint-disable-line react-hooks/exhaustive-deps

  function build(): Op | null {
    setLocal("");
    if (MULTI.has(op)) {
      if (!picked.length) {
        setLocal(t("data.clean.chooseColumns"));
        return null;
      }
      return { op, params: op === "convert_dates" ? { columns: picked, dayfirst } : { columns: picked } };
    }
    if (op === "fill_missing") return { op, params: strategy === "constant" ? { column, strategy, value } : { column, strategy } };
    if (op === "handle_outliers") return { op, params: { column, action } };
    if (op === "replace_values") {
      if (!from) {
        setLocal(t("data.clean.chooseValue"));
        return null;
      }
      return { op, params: { column, mapping: { [from]: to } } };
    }
    if (op === "add_column") {
      if (!newName.trim()) {
        setLocal(t("data.clean.chooseName"));
        return null;
      }
      return { op, params: { name: newName.trim(), how, left, right } };
    }
    if (op === "drop_missing_rows") return { op, params: picked.length ? { columns: picked } : {} };
    return { op, params: {} };
  }

  const multi = MULTI.has(op) || op === "drop_missing_rows";
  return (
    <div className="glass manual">
      <h3>{t("data.clean.manual")}</h3>
      <div className="opts">
        <label>
          {t("data.clean.manualOp")}
          <select value={op} onChange={(e) => { setOp(e.target.value as (typeof MANUAL_OPS)[number]); setLocal(""); }}>
            {MANUAL_OPS.map((o) => (
              <option key={o} value={o}>
                {t(`data.clean.ops.${o}`)}
              </option>
            ))}
          </select>
        </label>
        {SINGLE.has(op) && (
          <label>
            {t("data.clean.manualColumn")}
            <select value={column} onChange={(e) => setColumn(e.target.value)}>
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        )}
        {op === "fill_missing" && (
          <>
            <label>
              {t("data.clean.strategy")}
              <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                {["median", "mean", "mode", "constant"].map((k) => (
                  <option key={k} value={k}>
                    {t(`data.clean.strategies.${k}`)}
                  </option>
                ))}
              </select>
            </label>
            {strategy === "constant" && (
              <label>
                {t("data.clean.value")}
                <input value={value} maxLength={200} onChange={(e) => setValue(e.target.value)} />
              </label>
            )}
          </>
        )}
        {op === "replace_values" && (
          <>
            <label>
              {t("data.clean.replaceFrom")}
              <input list="replace-values" value={from} maxLength={200} onChange={(e) => setFrom(e.target.value)} />
            </label>
            <datalist id="replace-values">
              {[...new Set([...(columns.find((c) => c.name === column)?.top ?? []).map((v) => v.value), ...(columns.find((c) => c.name === column)?.sample ?? [])])].map((v) => (
                <option key={v} value={v} />
              ))}
            </datalist>
            <label>
              {t("data.clean.replaceTo")}
              <input value={to} maxLength={200} onChange={(e) => setTo(e.target.value)} />
            </label>
          </>
        )}
        {op === "add_column" && (
          <>
            <label>
              {t("data.clean.newName")}
              <input value={newName} maxLength={80} placeholder={t("data.clean.newNamePlaceholder")} onChange={(e) => setNewName(e.target.value)} />
            </label>
            <label>
              {t("data.clean.leftColumn")}
              <select value={left} onChange={(e) => setLeft(e.target.value)}>
                {names.map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label>
              {t("data.clean.how")}
              <select value={how} onChange={(e) => setHow(e.target.value)}>
                {["add", "sub", "mul", "div"].map((k) => (
                  <option key={k} value={k}>
                    {t(`data.clean.arith.${k}`)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("data.clean.rightColumn")}
              <select value={right} onChange={(e) => setRight(e.target.value)}>
                {names.map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
          </>
        )}
        {op === "handle_outliers" && (
          <label>
            {t("data.clean.action")}
            <select value={action} onChange={(e) => setAction(e.target.value)}>
              {["clip", "remove"].map((k) => (
                <option key={k} value={k}>
                  {t(`data.clean.actions.${k}`)}
                </option>
              ))}
            </select>
          </label>
        )}
        {op === "convert_dates" && (
          <label className="check">
            <input type="checkbox" checked={dayfirst} onChange={(e) => setDayfirst(e.target.checked)} /> {t("data.clean.dayfirst")}
          </label>
        )}
      </div>
      {multi && (
        <fieldset className="picker">
          <legend>{t("data.clean.manualColumns")}</legend>
          {names.map((n) => (
            <label key={n} className={picked.includes(n) ? "on" : ""}>
              <input type="checkbox" checked={picked.includes(n)} onChange={(e) => setPicked(e.target.checked ? [...picked, n] : picked.filter((x) => x !== n))} />
              {n}
            </label>
          ))}
        </fieldset>
      )}
      {(local || run.error) && (
        <p role="alert" className="form-alert">
          {local || run.error}
        </p>
      )}
      {run.effect && <Effect r={run.effect} />}
      <div className="actions">
        <button className="btn" type="button" onClick={() => { const o = build(); if (o) void run.see(o); }}>
          {t("data.clean.see")}
        </button>
        <button className="btn-primary" type="button" disabled={run.busy} onClick={() => { const o = build(); if (o) void run.apply(o); }}>
          {run.busy ? t("data.clean.applying") : t("data.clean.apply")}
        </button>
      </div>
    </div>
  );
}

function describe(t: ReturnType<typeof useTranslation>["t"], s: Step): string {
  const p = s.params as { columns?: string[]; column?: string; strategy?: string; action?: string; name?: string };
  return t(`data.clean.step.${s.op}`, {
    defaultValue: s.op,
    columns: (p.columns ?? []).join(", "),
    column: p.column,
    name: p.name,
    strategy: p.strategy ? t(`data.clean.strategies.${p.strategy}`).toLowerCase() : "",
    action: p.action ? t(`data.clean.actions.${p.action}`).toLowerCase() : "",
  });
}

export default function CleanPanel({ id, projectId, state, onState }: { id: string; projectId: number; state: CleanState; onState: (s: CleanState) => void }) {
  const { t } = useTranslation();
  const [error, setError] = useState("");
  const [note, setNote] = useState<CleanState | null>(null);
  const [siblings, setSiblings] = useState<DatasetSummary[]>([]);
  const [source, setSource] = useState("");

  useEffect(() => {
    api<{ datasets: DatasetSummary[] }>(`/api/projects/${projectId}/`)
      .then((p) => setSiblings(p.datasets.filter((d) => d.id !== id && (d.steps_count ?? 0) > 0)))
      .catch(() => setSiblings([]));
  }, [projectId, id, state.steps.length]);

  async function call(path: string, method: "DELETE" | "POST", body?: unknown) {
    setError("");
    setNote(null);
    try {
      const s = await api<CleanState>(`/api/datasets/${id}/clean/${path}`, { method, body });
      onState(s);
      return s;
    } catch (e) {
      setError(apiMessage(t, e));
      return null;
    }
  }

  async function replay() {
    if (!source) return;
    const s = await call("replay/", "POST", { source });
    if (s) setNote(s);
  }

  return (
    <div className="clean-layout">
      <p className="notice calm">{t("data.clean.intro")}</p>
      <p className="muted">{t("data.clean.size", { after: fmtNumber(state.n_rows, 0), cols: state.n_cols, before: fmtNumber(state.original.n_rows, 0) })}</p>
      {error && (
        <p role="alert" className="form-alert">
          {error}
        </p>
      )}

      <div className="clean-cols">
        <section aria-labelledby="sugg-h">
          <h3 id="sugg-h">{t("data.clean.suggestions")}</h3>
          {state.suggestions.length === 0 ? (
            <p className="glass empty-note">{t("data.clean.none")}</p>
          ) : (
            <ul className="sugg-list">
              {state.suggestions.map((s) => (
                <SuggestionCard key={s.id + JSON.stringify(s.params)} s={s} id={id} onState={onState} />
              ))}
            </ul>
          )}
          <ManualForm id={id} columns={state.profile.columns} onState={onState} />
        </section>

        <aside aria-labelledby="steps-h" className="steps-col">
          <div className="glass steps-box">
            <h3 id="steps-h">{t("data.clean.steps")}</h3>
            {state.steps.length === 0 ? (
              <p className="muted">{t("data.clean.noSteps")}</p>
            ) : (
              <ol className="timeline">
                {state.steps.map((s) => (
                  <li key={s.order}>
                    <span>{describe(t, s)}</span>
                    {s.summary.affected !== undefined && <small>{t("data.clean.step.affected", { count: s.summary.affected })}</small>}
                  </li>
                ))}
              </ol>
            )}
            <div className="actions">
              <button className="btn" type="button" disabled={!state.steps.length} onClick={() => void call("steps/last/", "DELETE")}>
                {t("data.clean.undo")}
              </button>
              <button className="btn danger" type="button" disabled={!state.steps.length} onClick={() => window.confirm(t("data.clean.resetConfirm")) && void call("steps/", "DELETE")}>
                {t("data.clean.reset")}
              </button>
            </div>
            <a className="btn-primary link-btn-lg" href={`/api/datasets/${id}/export/`} download>
              {t("data.clean.export")}
            </a>
          </div>

          {siblings.length > 0 && (
            <div className="glass steps-box">
              <h3>{t("data.clean.replayTitle")}</h3>
              <p className="muted">{t("data.clean.replayText")}</p>
              <div className="opts">
                <label>
                  <span className="sr-only">{t("data.clean.replayPick")}</span>
                  <select value={source} onChange={(e) => setSource(e.target.value)}>
                    <option value="">{t("data.clean.replayPick")}</option>
                    {siblings.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.steps_count})
                      </option>
                    ))}
                  </select>
                </label>
                <button className="btn" type="button" disabled={!source} onClick={() => void replay()}>
                  {t("data.clean.replay")}
                </button>
              </div>
              {note && (
                <div role="status" className="replay-note">
                  <p>{t("data.clean.replayDone", { count: note.applied ?? 0 })}</p>
                  <ul>
                    {(note.skipped ?? []).map((k, i) => (
                      <li key={i}>{t("data.clean.skipped", { op: t(`data.clean.ops.${k.op}`, { defaultValue: k.op }), why: t(`data.clean.errors.${k.reason}`, { column: k.column ?? "", defaultValue: k.reason }) })}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
