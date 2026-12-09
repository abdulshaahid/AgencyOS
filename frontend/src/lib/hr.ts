/** Stage 4 HR and payroll types. Sensitive fields arrive as null when the viewer may not see them. */
import type { Tone } from "./meta";

type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;
export interface Person { id: number; name: string; employee_code: string; job_title: string; department: string | null }

export interface Shift {
  id: number; name: string; start_time: string; end_time: string; grace_minutes: number; weekly_offs: number[];
  is_default: boolean; is_active: boolean;
}
export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export type EmployeeStatus = "PROBATION" | "CONFIRMED" | "NOTICE" | "SEPARATED";
export const EMPLOYEE_STATUS: Labelled<EmployeeStatus> = {
  PROBATION: { label: "On probation", tone: "amber" }, CONFIRMED: { label: "Confirmed", tone: "green" },
  NOTICE: { label: "Serving notice", tone: "orange" }, SEPARATED: { label: "Left", tone: "neutral" },
};
export interface Employee {
  id: number; person: Person; status: EmployeeStatus; joined_on: string | null; date_of_birth: string | null; gender: string;
  personal_email: string | null; address: string | null; emergency_contact: string | null; shift: Shift | null;
  probation_end: string | null; confirmed_on: string | null; notice_days: number; last_working_day: string | null;
  pan_last4: string | null; uan: string | null; esi_number: string | null; pt_state: string | null; tax_regime: string | null;
  bank_name: string | null; bank_account_last4: string | null; bank_ifsc: string | null; can_edit: boolean; updated_at: string;
}

export type StructureStatus = "DRAFT" | "PENDING" | "ACTIVE" | "SUPERSEDED" | "REJECTED";
export const STRUCTURE_STATUS: Labelled<StructureStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, PENDING: { label: "Awaiting approval", tone: "amber" },
  ACTIVE: { label: "Current", tone: "green" }, SUPERSEDED: { label: "Superseded", tone: "slate" }, REJECTED: { label: "Rejected", tone: "red" },
};
export interface SalaryStructure {
  id: number; employee_id: number; effective_from: string; status: StructureStatus; basic: string; hra: string;
  special_allowance: string; other_allowances: string; gross: string; annual_ctc: string; pf_enabled: boolean; esi_enabled: boolean;
  monthly_tds: string | null; other_deductions: string; note: string; approval_id: number | null; created_at: string;
}

export type RunStatus = "DRAFT" | "PENDING" | "APPROVED" | "PAID" | "REJECTED";
export const RUN_STATUS: Labelled<RunStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, PENDING: { label: "Awaiting approval", tone: "amber" },
  APPROVED: { label: "Approved, to pay", tone: "blue" }, PAID: { label: "Paid", tone: "green" }, REJECTED: { label: "Rejected", tone: "red" },
};
export interface PayrollRun {
  id: number; month: string; status: RunStatus; employees: number; gross: string; deductions: string; net: string;
  employer_cost: string; approval_id: number | null; journal: number | null; journal_number: string | null;
  payment_journal: number | null; payment_journal_number: string | null; paid_on: string | null; pay_from: number | null;
  pay_from_name: string | null; note: string; created_at: string; skipped?: string[];
}
export interface Payslip {
  id: number; number: string; person: Person; month: string; run: number; run_status: RunStatus; department_name: string | null;
  days_in_month: number; lop_days: string; paid_days: string; basic: string; hra: string; special_allowance: string;
  other_allowances: string; gross: string; pf_employee: string; esi_employee: string; professional_tax: string; tds: string;
  other_deductions: string; total_deductions: string; net_pay: string; pf_employer: string; esi_employer: string;
  notes: Record<string, unknown>;
}
export interface Statutory { month: string; pf: { employee: string; employer: string }; esi: { employee: string; employer: string }; professional_tax: string; tds: string }

export type ReviewStatus = "DRAFT" | "SHARED" | "ACKNOWLEDGED";
export const REVIEW_STATUS: Labelled<ReviewStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, SHARED: { label: "Shared", tone: "blue" }, ACKNOWLEDGED: { label: "Acknowledged", tone: "green" },
};
export const RATING = ["", "Needs improvement", "Developing", "Meets expectations", "Exceeds expectations", "Outstanding"];
export interface Review {
  id: number; person: Person; reviewer: Person | null; period: string; period_start: string; period_end: string; rating: number;
  strengths: string; improvements: string; goals: string; status: ReviewStatus; shared_at: string | null;
  acknowledged_at: string | null; employee_comment: string; created_at: string;
}

export type SeparationStatus = "REQUESTED" | "ACCEPTED" | "COMPLETED" | "WITHDRAWN";
export const SEPARATION_STATUS: Labelled<SeparationStatus> = {
  REQUESTED: { label: "Requested", tone: "amber" }, ACCEPTED: { label: "Serving notice", tone: "orange" },
  COMPLETED: { label: "Completed", tone: "neutral" }, WITHDRAWN: { label: "Withdrawn", tone: "slate" },
};
export const SEPARATION_KIND: Record<string, string> = {
  RESIGNATION: "Resignation", TERMINATION: "Termination", RETIREMENT: "Retirement", CONTRACT_END: "End of contract",
};
export interface Separation {
  id: number; person: Person; kind: string; status: SeparationStatus; notice_date: string; last_working_day: string | null;
  reason: string; accepted_by: string | null; accepted_at: string | null; exit_interview: string | null; completed_at: string | null;
  clearance: { id: number; area: string; item: string; done: boolean; done_by: string | null; done_at: string | null; note: string }[];
  can_manage: boolean; created_at: string;
}

export interface Form16 {
  employee: { id: number; name: string; code: string; pan_last4: string | null; regime: string };
  financial_year: string; assessment_year: string;
  months: { month: string; gross: string; pf: string; professional_tax: string; tds: string }[];
  gross_salary: string; standard_deduction: string; professional_tax: string; section_80c: string; taxable_income: string;
  tax_on_income: string; rebate_87a: string; cess: string; tax_payable: string; tds_deducted: string; balance: string;
}
