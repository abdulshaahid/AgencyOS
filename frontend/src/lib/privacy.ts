/** Privacy & data protection (DPDP Act 2023): requests, consents, retention, breaches, notice. */
import type { Tone } from "@/lib/meta";

export interface PersonRef { id: number; full_name: string; initials: string }

export type RequestKind = "ACCESS" | "CORRECTION" | "ERASURE" | "GRIEVANCE" | "NOMINATION";
export type RequestStatus = "OPEN" | "IN_PROGRESS" | "COMPLETED" | "REJECTED";

export interface DataRequest {
  id: number; number: string; kind: RequestKind; kind_label: string; status: RequestStatus; status_label: string;
  contact: number | null; contact_name: string | null;
  requester_name: string; requester_email: string; requester_phone: string; details: string;
  identity_verified: boolean; received_at: string; due_on: string; overdue: boolean;
  assigned_to: PersonRef | null; resolution: string; completed_at: string | null; completed_by: PersonRef | null;
  has_export: boolean; created_at: string;
}

export interface ErasurePreview {
  anonymised: Record<string, number>; retained: Record<string, number>; retained_reason: string; already_erased: boolean;
}

export interface Breach {
  id: number; number: string; title: string; description: string;
  severity: "LOW" | "MEDIUM" | "HIGH"; severity_label: string; status: "OPEN" | "CONTAINED" | "CLOSED"; status_label: string;
  occurred_at: string | null; detected_at: string; data_categories: string; affected_count: number | null;
  actions_taken: string; board_notified_at: string | null; principals_notified_at: string | null; board_due_at: string;
  closed_at: string | null; reported_by: PersonRef | null; created_at: string;
}

export interface RetentionRow {
  key: string; label: string; description: string; action: string; default_days: number; keep_days: number;
  active: boolean; last_run_at: string | null; last_count: number; due: number;
}

export interface Notice {
  id: number; version: string; body: string; grievance_officer: string; grievance_email: string;
  published_at: string | null; created_at: string;
}

export interface PrivacySummary {
  open_requests: number; overdue_requests: number; open_breaches: number; board_overdue: number;
  notice_version: string | null; consents_30d: number;
}

export interface ConsentState {
  current: { purpose: string; label: string; granted: boolean; since: string | null }[];
  history: { id: number; purpose: string; purpose_label: string; granted: boolean; method: string; method_label: string;
    notice_version: string; evidence: string; recorded_by: PersonRef | null; recorded_at: string }[];
  anonymised_at: string | null;
}

export const REQUEST_KIND: Record<RequestKind, { label: string; hint: string }> = {
  ACCESS: { label: "Access", hint: "A copy of the data we hold about them" },
  CORRECTION: { label: "Correction", hint: "Fix or update their details" },
  ERASURE: { label: "Erasure", hint: "Erase their personal details" },
  GRIEVANCE: { label: "Grievance", hint: "A complaint about how their data was handled" },
  NOMINATION: { label: "Nomination", hint: "Someone to act for them" },
};

export const REQUEST_STATUS: Record<RequestStatus, { label: string; tone: Tone }> = {
  OPEN: { label: "Received", tone: "blue" },
  IN_PROGRESS: { label: "In progress", tone: "orange" },
  COMPLETED: { label: "Completed", tone: "green" },
  REJECTED: { label: "Rejected", tone: "neutral" },
};

export const BREACH_SEVERITY: Record<Breach["severity"], { label: string; tone: Tone }> = {
  LOW: { label: "Low", tone: "neutral" }, MEDIUM: { label: "Medium", tone: "orange" }, HIGH: { label: "High", tone: "red" },
};

export const BREACH_STATUS: Record<Breach["status"], { label: string; tone: Tone }> = {
  OPEN: { label: "Open", tone: "red" }, CONTAINED: { label: "Contained", tone: "orange" }, CLOSED: { label: "Closed", tone: "green" },
};

export const CONSENT_METHOD: Record<string, string> = {
  VERBAL: "Verbal (recorded by staff)", WRITTEN: "Written or email", WEB_FORM: "Web form", PORTAL: "Portal", IMPORT: "Imported",
};

export const SECTION_LABEL: Record<string, string> = {
  enquiries: "Enquiries", activities: "Calls, meetings and notes", academy_students: "Academy enrolments",
  education_applicants: "Education applications", job_candidates: "Job candidacies", invoices: "Invoices",
};
