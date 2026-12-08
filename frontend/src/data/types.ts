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
