/** Stage 3 shared types: document checklists and visa cases (used by recruitment and admissions). */
import type { Tone } from "./meta";
import type { UserMini } from "./types";

type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;

export interface DocumentType {
  id: number; code: string; name: string; category: string; description: string; has_number: boolean;
  has_expiry: boolean; is_identity: boolean; is_active: boolean;
}

export type DocStatus = "PENDING" | "RECEIVED" | "VERIFIED" | "REJECTED" | "EXPIRED" | "WAIVED";
export const DOC_STATUS: Labelled<DocStatus> = {
  PENDING: { label: "To collect", tone: "slate" }, RECEIVED: { label: "To verify", tone: "blue" },
  VERIFIED: { label: "Verified", tone: "green" }, REJECTED: { label: "Rejected", tone: "red" },
  EXPIRED: { label: "Expired", tone: "orange" }, WAIVED: { label: "Not needed", tone: "neutral" },
};

export interface PersonDocument {
  id: number; document_type: DocumentType; status: DocStatus; is_required: boolean; min_validity_months: number;
  number: string | null; issuing_country: string; issued_on: string | null; expires_on: string | null;
  attachment: { id: number; name: string; size: number; scan_status: string } | null; has_attachment: boolean;
  restricted: boolean; note: string; rejection_reason: string; received_at: string | null; verified_at: string | null;
  verified_by: UserMini | null;
}
export interface DocSummary {
  total: number; required: number; verified: number; outstanding: string[]; expired: number; expiring_soon: number;
  rejected: number; complete: boolean;
}
export interface DocumentsOut { summary: DocSummary; results: PersonDocument[] }

export interface ChecklistItem {
  id?: number; document_type: DocumentType; document_type_id?: number; is_required: boolean; min_validity_months: number;
  instructions: string; position: number;
}
export interface ChecklistTemplate {
  id: number; name: string; department: { id: number; name: string; code: string } | null; applies_to: "CANDIDATE" | "APPLICANT";
  track: "" | "DOMESTIC" | "ABROAD" | "INDIA"; country: string; description: string; is_active: boolean;
  items: ChecklistItem[]; can_edit?: boolean;
}

export type VisaStatus = "PREPARING" | "SUBMITTED" | "BIOMETRICS" | "UNDER_REVIEW" | "APPROVED" | "REFUSED" | "WITHDRAWN";
export const VISA_STATUS: Labelled<VisaStatus> = {
  PREPARING: { label: "Preparing", tone: "slate" }, SUBMITTED: { label: "Submitted", tone: "blue" },
  BIOMETRICS: { label: "Biometrics", tone: "violet" }, UNDER_REVIEW: { label: "Under review", tone: "amber" },
  APPROVED: { label: "Approved", tone: "green" }, REFUSED: { label: "Refused", tone: "red" },
  WITHDRAWN: { label: "Withdrawn", tone: "neutral" },
};
/** Where a visa case can go next (the server checks the same). */
export const VISA_NEXT: Record<VisaStatus, VisaStatus[]> = {
  PREPARING: ["SUBMITTED", "WITHDRAWN"], SUBMITTED: ["BIOMETRICS", "UNDER_REVIEW", "APPROVED", "REFUSED", "WITHDRAWN"],
  BIOMETRICS: ["UNDER_REVIEW", "APPROVED", "REFUSED", "WITHDRAWN"], UNDER_REVIEW: ["APPROVED", "REFUSED", "WITHDRAWN"],
  APPROVED: [], REFUSED: [], WITHDRAWN: [],
};
export const VISA_TYPE: Record<string, string> = {
  EMPLOYMENT: "Employment", STUDENT: "Student", VISIT: "Visit", DEPENDENT: "Dependant", OTHER: "Other",
};
export interface VisaCase {
  id: number; number: string; country: string; visa_type: string; category: string; status: VisaStatus;
  reference_number: string; submitted_on: string | null; appointment_at: string | null; decision_on: string | null;
  valid_from: string | null; valid_until: string | null; refusal_reason: string; travel_date: string | null;
  travel_details: string; arrived_on: string | null; notes: string; owner: UserMini | null;
  department: { id: number; name: string } | null; can_edit: boolean; is_open: boolean; days_to_expiry: number | null;
  created_at: string; updated_at: string; version: number; application_id: number | null;
  candidate?: { id: number; code: string; name: string }; applicant?: { id: number; code: string; name: string };
}
