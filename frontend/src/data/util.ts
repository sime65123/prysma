import type { TFunction } from "i18next";
import i18n from "../i18n";
import { ApiError } from "../api";

export function fmtNumber(n: number | null | undefined, digits = 2): string {
  if (n === null || n === undefined) return "—";
  return new Intl.NumberFormat(i18n.language, { maximumFractionDigits: digits }).format(n);
}

export function fmtBytes(b: number): string {
  if (b < 1024) return `${b} o`;
  const unit = i18n.language === "fr" ? ["Ko", "Mo", "Go"] : ["KB", "MB", "GB"];
  let v = b / 1024;
  let i = 0;
  while (v >= 1024 && i < 2) {
    v /= 1024;
    i++;
  }
  return `${fmtNumber(v, 1)} ${unit[i]}`;
}

export function fmtDate(iso: string): string {
  return new Date(iso).toLocaleDateString(i18n.language, { day: "numeric", month: "short", year: "numeric" });
}

/** Message traduit pour une erreur de l'API (code du champ, ou du formulaire). */
export function apiMessage(t: TFunction, e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 0) return t("data.errors.network");
    if (e.status === 429) return t("data.errors.throttled");
    const cb = e.errors.combine?.[0];
    if (cb) return t(`data.combine.errors.${cb.code}`, { defaultValue: t("data.errors.unknown"), left: e.extra.left, right: e.extra.right, column: e.extra.column });
    const ch = e.errors.chart?.[0] ?? e.errors.analysis?.[0];
    if (ch) return t(`data.charts.errors.${ch.code}`, { defaultValue: t("data.errors.unknown"), column: e.extra.column });
    const op = e.errors.operation?.[0];
    if (op) return t(`data.clean.errors.${op.code}`, { defaultValue: t("data.errors.unknown"), column: e.extra.column });
    const first = Object.values(e.errors).flat()[0];
    if (first) return t(`data.errors.${first.code}`, { defaultValue: t("data.errors.unknown"), max_mb: e.extra.max_mb });
  }
  return t("data.errors.unknown");
}

export type ChartSpec = {
  kind: "bar" | "pie" | "line" | "area" | "scatter" | "histogram";
  x: string;
  y?: string;
  metric?: { fn: string; column?: string };
  limit?: number;
  bucket?: string;
  bins?: number;
  series?: string;
  stack?: boolean;
  sort?: "value_desc" | "value_asc" | "label";
};

/** Titre lisible proposé pour un graphique, à partir de sa définition. */
export function chartTitle(t: TFunction, s: ChartSpec): string {
  const m = s.metric ?? { fn: "count" };
  const what = m.fn === "count" ? t("data.charts.titles.count") : t("data.charts.titles.metric", { fn: t(`data.charts.fns.${m.fn}`).toLowerCase(), column: m.column });
  if (s.kind === "scatter") return t("data.charts.titles.scatter", { x: s.x, y: s.y });
  if (s.kind === "histogram") return t("data.charts.titles.histogram", { x: s.x });
  if (s.kind === "line" || s.kind === "area") return t("data.charts.titles.over", { what, x: s.x });
  return t("data.charts.titles.by", { what, x: s.x });
}
