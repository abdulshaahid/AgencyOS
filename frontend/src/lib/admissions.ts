/** Stage 3 education consultancy types (Study Abroad and India Education) and their labels. */
import type { Tone } from "./meta";
import type { UserMini } from "./types";

type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;
type Dept = { id: number; name: string; code: string } | null;

export type Destination = "ABROAD" | "INDIA";
export const DESTINATION: Record<Destination, string> = { ABROAD: "Study abroad", INDIA: "India" };
export const LEVEL: Record<string, string> = {
  FOUNDATION: "Foundation / pathway", CERTIFICATE: "Certificate", DIPLOMA: "Diploma", UG: "Undergraduate", PG: "Postgraduate",
  DOCTORATE: "Doctorate",
};
export const EDU_QUALIFICATION: Record<string, string> = {
  CLASS_10: "Class 10", CLASS_12: "Class 12", DIPLOMA: "Diploma", GRADUATE: "Graduate", POSTGRADUATE: "Post-graduate",
};

export type StudentStatus = "COUNSELLING" | "APPLYING" | "ADMITTED" | "ENROLLED" | "ON_HOLD" | "CLOSED";
export const STUDENT_STATUS: Labelled<StudentStatus> = {
  COUNSELLING: { label: "In counselling", tone: "slate" }, APPLYING: { label: "Applying", tone: "blue" },
  ADMITTED: { label: "Admission confirmed", tone: "green" }, ENROLLED: { label: "Joined course", tone: "violet" },
  ON_HOLD: { label: "On hold", tone: "amber" }, CLOSED: { label: "Closed", tone: "neutral" },
};

export interface StudentRow {
  id: number; code: string; name: string; phone: string; destination: Destination; status: StudentStatus;
  preferred_countries: string[]; preferred_fields: string[]; level_sought: string; target_intake: string;
  owner: UserMini | null; department: Dept; registered_on: string; next_follow_up_on: string | null;
  open_applications: number; offers: number; docs_outstanding: number; can_edit: boolean; created_at: string;
}
export interface Student extends Omit<StudentRow, "name" | "phone" | "open_applications" | "offers" | "docs_outstanding"> {
  contact: { id: number; name: string; phone: string; email: string; city: string };
  lead: { id: number; code: string; name: string } | null; budget: string | null; highest_qualification: string;
  academic_score: string; graduation_year: number | null; english_test: string; english_score: string;
  entrance_exam: string; entrance_score: string; guardian_name: string; guardian_phone: string; joined_on: string | null;
  notes: string; version: number; updated_at: string;
}

export interface Session {
  id: number; counsellor: UserMini | null; held_at: string; mode: "IN_PERSON" | "PHONE" | "VIDEO"; duration_minutes: number;
  summary: string; recommendations: string; next_steps: string; created_at: string;
}
export const SESSION_MODE: Record<string, string> = { IN_PERSON: "In person", PHONE: "Phone", VIDEO: "Video call" };

export interface Institution {
  id: number; name: string; kind: string; country: string; city: string; website: string; is_partner: boolean;
  commission_percent?: string; contact_name: string; contact_email: string; contact_phone: string; notes: string;
  is_active: boolean; department: Dept; owner: UserMini | null; program_count: number; can_edit: boolean; version: number;
  created_at: string;
}
export const INSTITUTION_KIND: Record<string, string> = { UNIVERSITY: "University", COLLEGE: "College", INSTITUTE: "Institute", SCHOOL: "School" };
export interface Program {
  id: number; institution_id: number; institution: { id: number; name: string; country: string; city: string; is_partner: boolean };
  name: string; level: string; discipline: string; duration_months: number; intakes: string[]; tuition_fee: string | null;
  currency: string; application_fee: string | null; entry_requirements: string; english_requirement: string; is_active: boolean;
}

export type AdmissionStatus = "SHORTLISTED" | "SUBMITTED" | "CONDITIONAL_OFFER" | "OFFER" | "ACCEPTED" | "FEE_PAID" | "CONFIRMED" | "REJECTED" | "WITHDRAWN" | "DEFERRED";
export const ADMISSION_STATUS: Labelled<AdmissionStatus> = {
  SHORTLISTED: { label: "Shortlisted", tone: "slate" }, SUBMITTED: { label: "Applied", tone: "blue" },
  CONDITIONAL_OFFER: { label: "Conditional offer", tone: "violet" }, OFFER: { label: "Offer", tone: "violet" },
  ACCEPTED: { label: "Offer accepted", tone: "amber" }, FEE_PAID: { label: "Deposit paid", tone: "orange" },
  CONFIRMED: { label: "Confirmed", tone: "green" }, REJECTED: { label: "Rejected", tone: "red" },
  WITHDRAWN: { label: "Withdrawn", tone: "neutral" }, DEFERRED: { label: "Deferred", tone: "brown" },
};
/** Where an application can go next (the server checks the same). */
export const ADMISSION_NEXT: Record<AdmissionStatus, AdmissionStatus[]> = {
  SHORTLISTED: ["SUBMITTED", "WITHDRAWN"], SUBMITTED: ["CONDITIONAL_OFFER", "OFFER", "REJECTED", "DEFERRED", "WITHDRAWN"],
  CONDITIONAL_OFFER: ["OFFER", "ACCEPTED", "REJECTED", "WITHDRAWN"], OFFER: ["ACCEPTED", "DEFERRED", "WITHDRAWN"],
  ACCEPTED: ["FEE_PAID", "WITHDRAWN"], FEE_PAID: ["CONFIRMED", "WITHDRAWN"], DEFERRED: ["WITHDRAWN"],
  CONFIRMED: [], REJECTED: [], WITHDRAWN: [],
};
export const ADMISSION_VERB: Partial<Record<AdmissionStatus, string>> = {
  SUBMITTED: "Mark applied", CONDITIONAL_OFFER: "Conditional offer", OFFER: "Offer received", ACCEPTED: "Offer accepted",
  FEE_PAID: "Deposit paid", CONFIRMED: "Confirm admission", REJECTED: "Rejected", WITHDRAWN: "Withdraw", DEFERRED: "Defer",
};
export interface Admission {
  id: number; applicant: { id: number; code: string; name: string; destination: Destination };
  program: { id: number; name: string; level: string; tuition_fee: string | null; currency: string };
  institution: { id: number; name: string; country: string; city: string }; intake: string; status: AdmissionStatus;
  reference: string; submitted_on: string | null; offer_on: string | null; offer_conditions: string; offer_expires_on: string | null;
  accepted_on: string | null; fee_amount: string | null; fee_currency: string; fee_paid_on: string | null; confirmed_on: string | null;
  closed_reason: string; status_changed_at: string; owner: UserMini | null; visa: { id: number; number: string; status: string } | null;
  can_edit: boolean; created_at: string;
}

export interface ServiceFee {
  id: number; applicant: { id: number; code: string; name: string }; description: string; amount?: string; paid_amount?: string;
  balance?: string; due_on: string | null; status: "DUE" | "PARTIAL" | "PAID" | "WAIVED"; waived_reason: string;
  payments?: { id: number; amount: string; paid_on: string; mode: string; reference: string; receipt_number: string; received_by: UserMini | null }[];
  can_edit: boolean; created_at: string;
}
export const SERVICE_FEE_STATUS: Labelled<ServiceFee["status"]> = {
  DUE: { label: "Due", tone: "amber" }, PARTIAL: { label: "Part paid", tone: "orange" }, PAID: { label: "Paid", tone: "green" },
  WAIVED: { label: "Waived", tone: "neutral" },
};

export interface AdmissionsSummary {
  period: { from: string; to: string };
  kpis: { enquiries: number; registrations: number; counselling_sessions: number; applications: number; offers: number; visas_approved: number; visas_refused: number; confirmed_admissions: number; fee_collections: string | number | null };
  now: { active_students: number; pipeline: Partial<Record<AdmissionStatus, number>>; offers_expiring: number; open_visas: number; documents_expiring: number; follow_ups_due: number; fees_outstanding: string | number | null };
}
