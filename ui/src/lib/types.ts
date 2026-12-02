export interface Row {
  design: string;
  coverage: number;
  coverage_last_quarter: number;
  auto_precision: number | null;
  errors_per_1000: number;
  correction_rate: number;
  match_coverage: number;
  match_precision: number | null;
  minutes_per_100: number;
  eur_per_invoice: number;
  model_share: number;
  p95_latency_ms: number;
}

export interface Cell { coverage_last_quarter: number; auto_precision: number; cells: number; below_target: number; worst: number | null }

export interface Snapshot {
  source: string;
  seeds: number[];
  generated: string | null;
  firms: number;
  dossiers: number;
  invoices_per_design: number;
  labels: Record<string, string>;
  table: Row[];
  curve: Record<string, { coverage: number[]; auto_precision: (number | null)[]; errors_per_1000: number[] }>;
  dossier_months?: { seed: number; dossiers: string[]; coverage: number[][] };
  guarantee: { target: number; normal: Record<string, Cell>; unusual_conventions: Record<string, Cell> };
  extraction: Record<string, Record<string, { read_right: number; model_share: number; auto_read_errors_per_1000: number; n: number } | number>>;
  matching: Record<string, Record<string, { coverage: number | null; precision: number | null; n: number }>>;
  revision: { budget_share: number; entries: number; planted: number; recall: number; precision: number; random_recall: number; llm_recall: number; llm_false_flags: number;
    by_kind: Record<string, { planted: number; found: number }> };
  rollout: Record<string, { estimate: number; lo: number; hi: number; truth: number } | number>;
  einvoicing: Record<string, { coverage_last_quarter: number; model_share: number; minutes_per_100: number; eur_per_invoice: number }>;
}
