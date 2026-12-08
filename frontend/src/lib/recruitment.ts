/** Stage 3 recruitment types (Job Consultancy and Abroad Job Consultancy) and their labels. */
import type { Tone } from "./meta";
import type { UserMini } from "./types";

type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;
type Dept = { id: number; name: string; code: string } | null;
export type Named = { id: number; name: string };

export const QUALIFICATION: Record<string, string> = {
  BELOW_10: "Below Class 10", CLASS_10: "Class 10", CLASS_12: "Class 12", ITI: "ITI / trade", DIPLOMA: "Diploma",
  GRADUATE: "Graduate", POSTGRADUATE: "Post-graduate", DOCTORATE: "Doctorate",
};
export type Track = "DOMESTIC" | "ABROAD";
export const TRACK: Record<Track, string> = { DOMESTIC: "Domestic", ABROAD: "Overseas" };

export type CandidateStatus = "REGISTERED" | "VERIFIED" | "PLACED" | "ON_HOLD" | "INACTIVE";
export const CANDIDATE_STATUS: Labelled<CandidateStatus> = {
  REGISTERED: { label: "Registered", tone: "slate" }, VERIFIED: { label: "Profile verified", tone: "blue" },
  PLACED: { label: "Placed", tone: "green" }, ON_HOLD: { label: "On hold", tone: "amber" },
  INACTIVE: { label: "Inactive", tone: "neutral" },
};
export type Eligibility = "PENDING" | "ELIGIBLE" | "NOT_ELIGIBLE";
export const ELIGIBILITY: Labelled<Eligibility> = {
  PENDING: { label: "Not checked", tone: "slate" }, ELIGIBLE: { label: "Eligible", tone: "green" },
  NOT_ELIGIBLE: { label: "Not eligible", tone: "red" },
};

export interface CandidateRow {
  id: number; code: string; name: string; phone: string; track: Track; status: CandidateStatus; headline: string;
  experience_years: string; highest_qualification: string; preferred_locations: string[]; eligibility: Eligibility;
  owner: UserMini | null; department: Dept; skills: Named[]; registered_on: string; next_follow_up_on: string | null;
  open_applications: number; docs_outstanding: number; can_edit: boolean; created_at: string;
}
export interface Candidate extends Omit<CandidateRow, "name" | "phone" | "open_applications" | "docs_outstanding"> {
  contact: { id: number; name: string; phone: string; email: string; city: string; country: string };
  lead: { id: number; code: string; name: string } | null; current_title: string; current_employer: string;
  categories: Named[]; languages: string[]; willing_to_relocate: boolean; notice_period_days: number;
  current_salary: string | null; expected_salary: string | null; nationality: string; verified_at: string | null;
  verified_by: UserMini | null; resume_approved_at: string | null; resume_approved_by: UserMini | null;
  eligibility_note: string; eligibility_checked_at: string | null; eligibility_checked_by: UserMini | null;
  share_consent: boolean; share_consent_at: string | null; notes: string; business_unit: Named | null;
  experiences: { id: number; title: string; employer: string; location: string; start_date: string | null; end_date: string | null; is_current: boolean; description: string }[];
  qualifications: { id: number; level: string; title: string; institution: string; year: number | null; score: string }[];
  version: number; updated_at: string;
}

export type EmployerStatus = "PROSPECT" | "ACTIVE" | "INACTIVE";
export const EMPLOYER_STATUS: Labelled<EmployerStatus> = {
  PROSPECT: { label: "Prospect", tone: "slate" }, ACTIVE: { label: "Active", tone: "green" }, INACTIVE: { label: "Inactive", tone: "neutral" },
};
export const FEE_BASIS: Record<string, string> = { PERCENT: "% of first-year salary", FIXED: "Fixed per hire", NONE: "No placement fee" };
export interface Employer {
  id: number; code: string; name: string; industry: string; country: string; city: string; website: string;
  contact_name: string; contact_email: string; contact_phone: string; status: EmployerStatus; is_verified: boolean;
  verified_at: string | null; verified_by: UserMini | null; verification_note: string; fee_basis?: string;
  fee_value?: string; replacement_days: number; payment_terms_days: number; notes: string; owner: UserMini | null;
  department: Dept; open_vacancies: number; placements_count: number; can_edit: boolean; version: number; created_at: string;
}

export type VacancyStatus = "DRAFT" | "OPEN" | "ON_HOLD" | "FILLED" | "CLOSED";
export const VACANCY_STATUS: Labelled<VacancyStatus> = {
  DRAFT: { label: "Draft", tone: "slate" }, OPEN: { label: "Open", tone: "blue" }, ON_HOLD: { label: "On hold", tone: "amber" },
  FILLED: { label: "Filled", tone: "green" }, CLOSED: { label: "Closed", tone: "neutral" },
};
export interface Requirement { id?: number; kind: "SKILL" | "LANGUAGE" | "CERTIFICATE"; skill_id: number | null; value: string; label?: string; is_mandatory: boolean; weight: number }
export interface Vacancy {
  id: number; code: string; employer_id: number; employer: { id: number; name: string; code: string; country: string; is_verified: boolean };
  title: string; category_id: number | null; category: Named | null; description: string; location: string; country: string;
  openings: number; employment_type: string; experience_min: string; experience_max: string | null; qualification_min: string;
  salary_min: string | null; salary_max: string | null; salary_currency: string; salary_period: "MONTH" | "YEAR";
  benefits: string; status: VacancyStatus; is_verified: boolean; opened_on: string | null; closes_on: string | null;
  requirements: Requirement[]; owner: UserMini | null; recruiters: UserMini[]; department: Dept;
  pipeline: Record<string, number> | null; joined: number; can_edit: boolean; version: number; created_at: string;
}

export type Stage = "SHORTLISTED" | "SUBMITTED" | "INTERVIEW" | "SELECTED" | "OFFERED" | "JOINED" | "REJECTED" | "WITHDRAWN";
export const STAGE: Labelled<Stage> = {
  SHORTLISTED: { label: "Shortlisted", tone: "slate" }, SUBMITTED: { label: "Submitted", tone: "blue" },
  INTERVIEW: { label: "Interviewing", tone: "violet" }, SELECTED: { label: "Selected", tone: "amber" },
  OFFERED: { label: "Offered", tone: "orange" }, JOINED: { label: "Joined", tone: "green" },
  REJECTED: { label: "Rejected", tone: "red" }, WITHDRAWN: { label: "Withdrawn", tone: "neutral" },
};
export const OPEN_STAGES: Stage[] = ["SHORTLISTED", "SUBMITTED", "INTERVIEW", "SELECTED", "OFFERED"];

export interface MatchCriterion { key: string; label: string; weight: number; met: boolean | null; mandatory: boolean; detail: string }
export interface MatchResult { score: number; eligible: boolean; missing: string[]; criteria: MatchCriterion[] }

export interface InterviewMini {
  id: number; round: number; title: string; scheduled_at: string; mode: string; location: string; interviewer: string;
  status: "SCHEDULED" | "COMPLETED" | "NO_SHOW" | "CANCELLED"; result: string; duration_minutes: number; cancel_reason: string;
  feedback: { id: number; source: string; given_by: string; rating: number | null; recommendation: string; strengths: string; concerns: string; created_at: string }[];
}
export interface Offer {
  id: number; position: string; salary: string; salary_currency: string; salary_period: string; offered_on: string;
  respond_by: string | null; joining_date: string | null; status: "EXTENDED" | "ACCEPTED" | "DECLINED" | "WITHDRAWN";
  responded_on: string | null; decline_reason: string;
}
export interface Application {
  id: number; stage: Stage; match_score: number; match_detail: MatchResult; override_reason: string;
  candidate: { id: number; code: string; name: string; track: Track; status: CandidateStatus; eligibility: Eligibility; share_consent: boolean };
  vacancy: { id: number; code: string; title: string; employer: Named; country: string; location: string; is_verified: boolean; status: VacancyStatus };
  submitted_at: string | null; stage_changed_at: string; closed_reason: string; closed_at_stage: string; owner: UserMini | null;
  offer: Offer | null; interviews: InterviewMini[] | null; placement_id: number | null; can_edit: boolean; created_at: string;
}
export const INTERVIEW_MODE: Record<string, string> = { IN_PERSON: "In person", VIDEO: "Video call", PHONE: "Phone" };
export const INTERVIEW_RESULT: Record<string, string> = { "": "Awaiting result", PASSED: "Cleared", FAILED: "Not cleared", ON_HOLD: "On hold" };
export interface Interview extends InterviewMini {
  application_id: number; candidate: { id: number; code: string; name: string };
  vacancy: { id: number; code: string; title: string; employer: string }; created_at: string;
}

export interface CheckIn { id: number; label: string; due_on: string; outcome: "" | "SETTLED" | "CONCERN" | "LEFT"; note: string; done_at: string | null; done_by: UserMini | null }
export const CHECKIN_OUTCOME: Record<string, string> = { "": "Due", SETTLED: "Settled in", CONCERN: "Concern raised", LEFT: "Has left" };
export interface Placement {
  id: number; candidate: { id: number; code: string; name: string }; employer: Named;
  vacancy: { id: number; code: string; title: string; country: string }; joined_on: string; salary: string;
  salary_currency: string; salary_period: string; guarantee_until: string | null; status: "ACTIVE" | "COMPLETED" | "LEFT";
  left_on: string | null; left_reason: string; replacement_due: boolean; placement_fee?: string; fee_status?: string;
  owner: UserMini | null; check_ins: CheckIn[]; can_edit: boolean; created_at: string;
}
export const PLACEMENT_STATUS: Labelled<Placement["status"]> = {
  ACTIVE: { label: "In guarantee", tone: "blue" }, COMPLETED: { label: "Completed", tone: "green" }, LEFT: { label: "Left", tone: "red" },
};
export const PLACEMENT_FEE_STATUS: Record<string, string> = { NONE: "No fee", TO_INVOICE: "To invoice", INVOICED: "Invoiced", PAID: "Paid", WAIVED: "Waived" };

export type FeeStatus = "DUE" | "PAID" | "WAIVED" | "REFUNDED";
export const FEE_STATUS: Labelled<FeeStatus> = {
  DUE: { label: "Due", tone: "amber" }, PAID: { label: "Paid", tone: "green" }, WAIVED: { label: "Waived", tone: "neutral" },
  REFUNDED: { label: "Refunded", tone: "violet" },
};
export const FEE_KIND: Record<string, string> = {
  REGISTRATION: "Registration fee", DOCUMENTATION: "Documentation charges", SERVICE: "Service charge (overseas)", OTHER: "Other",
};
export const PAY_MODE: Record<string, string> = { UPI: "UPI", CASH: "Cash", CARD: "Card", BANK: "Bank transfer", CHEQUE: "Cheque" };
export interface CandidateFee {
  id: number; candidate: { id: number; code: string; name: string }; kind: string; description: string; amount?: string;
  status: FeeStatus; due_on: string | null; paid_on: string | null; mode: string; reference: string; receipt_number: string;
  received_by: UserMini | null; legal_note: string; acknowledged: boolean; closed_reason: string; closed_on: string | null;
  can_edit: boolean; created_at: string;
}
export interface FeePolicy { legal_note: string; require_acknowledgement: boolean; caps: Record<string, number> }

export interface RecruitmentSummary {
  period: { from: string; to: string };
  kpis: Record<"registrations" | "verified_profiles" | "employer_leads" | "vacancies_opened" | "verified_vacancies" | "submissions" | "interviews" | "offers" | "placements" | "visas_approved" | "visas_refused", number>;
  now: { open_vacancies: number; openings: number; available_candidates: number; pipeline: Partial<Record<Stage, number>>; open_visas: number; documents_expiring: number; check_ins_due: number; replacements_due: number };
  upcoming_interviews: { id: number; scheduled_at: string; title: string; mode: string; candidate: Named; vacancy: { id: number; title: string; employer: string } }[];
}

/** "₹2.4L – 3.6L / yr" style salary range. */
export function salaryRange(min: string | null, max: string | null, currency: string, period: string): string {
  const f = (v: string) => {
    const n = Number(v);
    if (currency === "INR" && n >= 100000) return `${(n / 100000).toFixed(n % 100000 ? 1 : 0)}L`;
    return n.toLocaleString("en-IN");
  };
  const sym = currency === "INR" ? "₹" : `${currency} `;
  if (!min && !max) return "—";
  const range = min && max ? `${f(min)} – ${f(max)}` : f((min || max)!);
  return `${sym}${range} / ${period === "MONTH" ? "month" : "year"}`;
}
