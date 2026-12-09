/** Stage 4 KPI engine types. */
export type KpiUnit = "COUNT" | "MONEY" | "PERCENT" | "RATING";
export type KpiKind = "METRIC" | "FORMULA" | "MANUAL";
export const KPI_KIND: Record<KpiKind, string> = { METRIC: "Measured from records", FORMULA: "Formula over other KPIs", MANUAL: "Entered each period" };
export const KPI_UNIT: Record<KpiUnit, string> = { COUNT: "Number", MONEY: "Amount (₹)", PERCENT: "Percentage", RATING: "Rating" };
export const AGGREGATION: Record<string, string> = { count: "Count", distinct: "Count distinct", sum: "Sum", avg: "Average" };

export interface KpiDefinition {
  id: number; key: string; name: string; description: string; department_id: number | null; department_name: string | null;
  business_unit_id: number | null; business_unit_name: string | null; kind: KpiKind; source: string; aggregation: string; field: string;
  date_field: string; filters: Record<string, unknown>; flags: string[]; formula: string; unit: KpiUnit; higher_is_better: boolean;
  position: number; on_scorecard: boolean; is_system: boolean; is_active: boolean;
}
export interface KpiSource {
  key: string; label: string; levels: string[];
  dates: { field: string; label: string }[]; filters: { field: string; label: string }[]; numbers: { field: string; label: string }[];
  distinct: { field: string; label: string }[]; flags: { key: string; label: string }[];
}
export interface ScoreRow {
  id: number; key: string; name: string; unit: KpiUnit; kind: KpiKind; higher_is_better: boolean; description: string;
  value: string | null; previous: string | null; target: string | null; target_id: number | null; is_baseline: boolean;
  achievement: number | null; period_elapsed: number | null;
}
export interface Scorecard { level: string; label: string; period: "MONTH" | "QUARTER"; start: string; end: string; results: ScoreRow[] }
export interface KpiEntry {
  id: number; kpi_id: number; kpi_name: string; period: "MONTH" | "QUARTER"; period_start: string; department: number | null;
  business_unit: number | null; team: number | null; user: number | null; value: string; note: string;
}

/** Format a KPI value by its unit. */
export function kpiValue(v: string | null | undefined, unit: KpiUnit): string {
  if (v === null || v === undefined || v === "") return "—";
  const n = Number(v);
  if (unit === "MONEY") return `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
  if (unit === "PERCENT") return `${n.toLocaleString("en-IN", { maximumFractionDigits: 1 })}%`;
  if (unit === "RATING") return n.toFixed(1);
  return n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}
