export type Kind = "numeric" | "categorical" | "text" | "datetime" | "boolean" | "empty";

export interface Histogram {
  counts: number[];
  edges: (number | string | null)[];
}

export interface ColumnProfile {
  name: string;
  kind: Kind;
  dtype: string;
  missing: number;
  missing_pct: number;
  unique: number;
  sample: string[];
  warnings: string[];
  top?: { value: string; count: number }[];
  stats?: {
    min?: number | string | null;
    max?: number | string | null;
    mean?: number | null;
    median?: number | null;
    std?: number | null;
    outliers?: number;
    histogram?: Histogram;
    true?: number;
    false?: number;
    span_days?: number;
    avg_length?: number | null;
  };
}

export interface Profile {
  n_rows: number;
  n_cols: number;
  missing_cells: number;
  completeness_pct: number;
  duplicate_rows: number;
  complete_rows: number;
  issues: number;
  kinds: Record<Kind, number>;
  columns: ColumnProfile[];
}

export interface Project {
  id: number;
  name: string;
  description: string;
  dataset_count: number;
  last_used_at: string;
  datasets?: DatasetSummary[];
}

export interface DatasetSummary {
  id: string;
  project: number;
  name: string;
  original_name: string;
  fmt: "csv" | "xlsx";
  size_bytes: number;
  n_rows: number;
  n_cols: number;
  sheets: string[];
  options: { sheet?: string; delimiter?: string; encoding?: string };
  created_at: string;
  steps_count?: number;
  source?: { kind: "join" | "concat" } | null;
  issues?: number | null;
  completeness_pct?: number | null;
}

export interface Dataset extends DatasetSummary {
  profile: Profile;
}

export interface Preview {
  columns: string[];
  rows: (string | number | boolean | null)[][];
  offset: number;
  total: number;
}

export interface Suggestion {
  id: string;
  op: string;
  params: Record<string, unknown>;
  reason: string;
  affected: number;
  columns: string[];
}

export interface Step {
  order: number;
  op: string;
  params: Record<string, unknown>;
  summary: { affected?: number; lost?: number };
}

export interface CleanState {
  steps: Step[];
  profile: Profile;
  suggestions: Suggestion[];
  n_rows: number;
  n_cols: number;
  original: { n_rows: number; n_cols: number; issues: number | null };
  applied?: number;
  skipped?: { op: string; reason: string; column?: string }[];
}

export interface DryRun {
  affected: number;
  rows_before: number;
  rows_after: number;
  kind: "cells" | "rows" | "columns";
  examples: { column?: string; before?: unknown; after?: unknown; row?: unknown[] }[];
}

export interface CombinePreview {
  report: { rows: number; both?: number; left_only?: number; right_only?: number; left_rows?: number; right_rows?: number; parts?: number[]; columns_partial?: string[] };
  columns: string[];
  rows: (string | number | boolean | null)[][];
  n_rows: number;
  n_cols: number;
}

export type Box = { name: string; min: number; q1: number; median: number; q3: number; max: number; count: number; outliers: number[]; n_outliers: number };
export type ChartData =
  | { kind: "bar" | "pie" | "line" | "area"; labels: (string | number)[]; values: number[]; truncated?: boolean; series?: { name: string; values: (number | null)[] }[] }
  | { kind: "scatter"; points: number[][]; total: number; correlation: number | null; sized?: boolean; groups?: { name: string; points: number[][] }[] }
  | { kind: "histogram"; bins: { from: number; to: number; count: number }[] }
  | { kind: "boxplot"; boxes: Box[] }
  | { kind: "heatmap"; x_labels: string[]; y_labels: string[]; cells: [number, number, number][]; min: number; max: number };

export interface SavedChart {
  id: number;
  dataset: string;
  dataset_name?: string;
  title: string;
  spec: import("./util").ChartSpec;
  data?: ChartData;
  error?: { code: string; column?: string };
}

export interface Suggested {
  spec: import("./util").ChartSpec;
  why: string | null;
  data: ChartData;
}

export interface DashboardInfo {
  id: number;
  project: number;
  name: string;
  chart_ids: number[];
  charts?: SavedChart[];
}

export interface MlPlan {
  task: "regression" | "classification";
  rows: number;
  target_missing: number;
  features: string[];
  excluded: { name: string; reason: string }[];
  classes: string[] | null;
  warnings: string[];
}

export type MlColumn = { kind: "number"; min: number; max: number; median: number } | { kind: "date" } | { kind: "category"; values: string[] };

export interface MlModel {
  id: string;
  dataset: string;
  name: string;
  target: string;
  status: "pending" | "running" | "done" | "failed";
  stage: string;
  error: { code: string; [k: string]: unknown } | null;
  created_at: string;
  task: "regression" | "classification" | null;
  verdict: "good" | "fair" | "weak" | null;
  best: string | null;
  metrics: Record<string, number> | null;
  rows_used?: number;
  features?: string[];
  excluded?: { name: string; reason: string }[];
  models?: { name: string; family: string; cv_score?: number; best?: boolean; skipped?: boolean; failed?: boolean }[];
  importance?: { name: string; share: number }[];
  alerts?: string[];
  columns?: Record<string, MlColumn>;
  classes?: string[] | null;
  fit?: [number, number][];
  confusion?: { labels: string[]; matrix: number[][] };
  seconds?: number;
}

export interface MlPrediction {
  prediction: number | string;
  probabilities?: { label: string; p: number }[];
}
