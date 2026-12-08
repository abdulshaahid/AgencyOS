/** Stage 2 types (IT delivery, quotations & contracts, support) and their labels. */
import type { Tone } from "./meta";
import type { UserMini } from "./types";

type Mini = { id: number; name: string };
type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;

// ------------------------------------------------------------------ projects
export type BillingType = "FIXED" | "TM" | "RETAINER" | "NON_BILLABLE";
export const BILLING_TYPE: Record<BillingType, string> = {
  FIXED: "Fixed price", TM: "Time & materials", RETAINER: "Retainer", NON_BILLABLE: "Non-billable",
};
export type Health = "GOOD" | "AT_RISK" | "OFF_TRACK" | "CLOSED";
export const HEALTH: Labelled<Health> = {
  GOOD: { label: "On track", tone: "green" }, AT_RISK: { label: "At risk", tone: "amber" },
  OFF_TRACK: { label: "Off track", tone: "red" }, CLOSED: { label: "Closed", tone: "neutral" },
};

export type MilestoneStatus = "PLANNED" | "IN_PROGRESS" | "AWAITING_APPROVAL" | "COMPLETED" | "CANCELLED";
export const MILESTONE_STATUS: Labelled<MilestoneStatus> = {
  PLANNED: { label: "Planned", tone: "slate" }, IN_PROGRESS: { label: "In progress", tone: "blue" },
  AWAITING_APPROVAL: { label: "Awaiting client", tone: "violet" }, COMPLETED: { label: "Completed", tone: "green" },
  CANCELLED: { label: "Cancelled", tone: "neutral" },
};
export interface Milestone {
  id: number; project_id: number; name: string; description: string; position: number; start_date: string | null;
  due_date: string | null; status: MilestoneStatus; completed_on: string | null; amount?: string | null;
  requires_client_approval: boolean; task_total: number; task_done: number; deliverable_total: number;
  deliverable_approved: number; open_issues: number; on_time: boolean | null; is_overdue: boolean; created_at: string;
}

export type DeliverableStatus = "PENDING" | "IN_PROGRESS" | "SUBMITTED" | "APPROVED" | "CHANGES_REQUESTED";
export const DELIVERABLE_STATUS: Labelled<DeliverableStatus> = {
  PENDING: { label: "Not started", tone: "slate" }, IN_PROGRESS: { label: "In progress", tone: "blue" },
  SUBMITTED: { label: "With the client", tone: "violet" }, APPROVED: { label: "Approved", tone: "green" },
  CHANGES_REQUESTED: { label: "Changes requested", tone: "orange" },
};
export interface Deliverable {
  id: number; project_id: number; milestone_id: number | null; milestone: Mini | null; title: string; description: string;
  due_date: string | null; status: DeliverableStatus; round: number; submitted_at: string | null; submitted_by: UserMini | null;
  decided_on: string | null; decided_by_name: string; decision_note: string; recorded_by: UserMini | null;
  rating: number | null; created_at: string;
}

export type Severity = "CRITICAL" | "MAJOR" | "MINOR" | "TRIVIAL";
export const SEVERITY: Labelled<Severity> = {
  CRITICAL: { label: "Critical", tone: "red" }, MAJOR: { label: "Major", tone: "orange" },
  MINOR: { label: "Minor", tone: "amber" }, TRIVIAL: { label: "Trivial", tone: "slate" },
};
export type IssueStatus = "OPEN" | "IN_PROGRESS" | "FIXED" | "CLOSED" | "WONT_FIX";
export const ISSUE_STATUS: Labelled<IssueStatus> = {
  OPEN: { label: "Open", tone: "red" }, IN_PROGRESS: { label: "Fixing", tone: "blue" },
  FIXED: { label: "Fixed, to verify", tone: "violet" }, CLOSED: { label: "Closed", tone: "green" },
  WONT_FIX: { label: "Won't fix", tone: "neutral" },
};
export const ISSUE_SOURCE: Record<string, string> = {
  QA: "QA / testing", CLIENT: "Client", PRODUCTION: "Production / support", INTERNAL: "Internal",
};
export type IssueAction = "start" | "fix" | "verify" | "reopen" | "wont_fix";
export const ISSUE_ACTION: Record<IssueAction, string> = {
  start: "Start fixing", fix: "Mark fixed", verify: "Verify & close", reopen: "Reopen", wont_fix: "Won't fix",
};
export interface Issue {
  id: number; code: string; number: number; project: { id: number; name: string; key: string; color: string };
  title: string; description: string; steps: string; severity: Severity; status: IssueStatus; source: string;
  environment: string; reported_by: UserMini | null; assignee: UserMini | null;
  task: { id: number; code: string; title: string } | null; milestone: Mini | null; fixed_by: UserMini | null;
  fixed_at: string | null; closed_by: UserMini | null; closed_at: string | null; reopen_count: number;
  ticket_count: number; permissions: { actions: IssueAction[]; edit: boolean; assign: boolean };
  created_at: string; updated_at: string;
}

export type PaymentStatus = "PENDING" | "PARTIAL" | "PAID" | "OVERDUE" | "CANCELLED";
export const PAYMENT_STATUS: Labelled<PaymentStatus> = {
  PENDING: { label: "Pending", tone: "slate" }, PARTIAL: { label: "Part paid", tone: "amber" },
  PAID: { label: "Paid", tone: "green" }, OVERDUE: { label: "Overdue", tone: "red" },
  CANCELLED: { label: "Cancelled", tone: "neutral" },
};
export const PAYMENT_KIND: Record<string, string> = {
  ADVANCE: "Advance", MILESTONE: "Milestone", FINAL: "Final payment", RETAINER: "Retainer", OTHER: "Other",
};
export const RECEIPT_MODE: Record<string, string> = { BANK: "Bank transfer", UPI: "UPI", CHEQUE: "Cheque", CARD: "Card", CASH: "Cash" };
export interface Receipt {
  id: number; number: string; payment: number; amount: string; received_on: string; mode: string; reference: string;
  recorded_by: UserMini | null; created_at: string;
}
export interface Payment {
  id: number; project_id: number; milestone_id: number | null; milestone: Mini | null; kind: string; label: string;
  amount: string; due_date: string | null; status: PaymentStatus; received_amount: string; outstanding: string;
  position: number; receipts: Receipt[]; created_at: string;
}
export const EXPENSE_CATEGORY: Record<string, string> = {
  SOFTWARE: "Software & licences", HOSTING: "Hosting & cloud", CONTRACTOR: "Contractor / freelancer", TRAVEL: "Travel",
  HARDWARE: "Hardware & devices", OTHER: "Other",
};
export const EXPENSE_STATUS: Labelled<"PENDING" | "APPROVED" | "REJECTED"> = {
  PENDING: { label: "Awaiting approval", tone: "amber" }, APPROVED: { label: "Approved", tone: "green" },
  REJECTED: { label: "Rejected", tone: "red" },
};
export interface Expense {
  id: number; project_id: number; date: string; category: string; description: string; vendor: string; amount: string;
  status: "PENDING" | "APPROVED" | "REJECTED"; submitted_by: UserMini | null; approval_id: number | null;
  decided_at: string | null; created_at: string;
}

export interface DeliveryStats {
  milestones: { total: number; completed: number; overdue: number; on_time_rate: number | null };
  issues: { open: number; critical_open: number; closed: number };
  deliverables: { total: number; awaiting_client: number; approved: number };
  client_rating: number | null;
}
export interface Profitability {
  basis: string; billing_type: BillingType; revenue: string; labour_cost: string; expenses: string; total_cost: string;
  margin: string; margin_pct: number | null; scheduled: string; received: string; outstanding: string; overdue: string;
  cash_position: string; pending_expenses: string;
  hours: { logged: string; billable: string; budget: string; burn_pct: number | null };
  monthly: { month: string; labour: string; expenses: string; received: string }[];
  people: { user: { id: number; full_name: string; initials: string }; hours: string; cost?: string }[];
}
type Money = Pick<Profitability, "revenue" | "total_cost" | "margin" | "margin_pct" | "received" | "outstanding" | "overdue">;
export interface PortfolioRow extends DeliveryStats {
  id: number; name: string; key: string; color: string; status: string; client: Mini; due_date: string | null;
  manager: { id: number; full_name: string; initials: string }; health: Health; open_tickets: number;
  breached_tickets: number; finance?: Money;
}
export interface Portfolio {
  summary: {
    projects: number; active: number; off_track: number; at_risk: number; on_time_rate: number | null;
    client_rating: number | null; open_bugs: number; open_tickets: number; breached_tickets: number;
    finance?: Omit<Money, "margin_pct"> & { margin_pct: number | null };
  };
  results: PortfolioRow[];
}

// ------------------------------------------------------------------ quotations & contracts
export type QuotationStatus = "DRAFT" | "PENDING_APPROVAL" | "APPROVED" | "SENT" | "ACCEPTED" | "DECLINED" | "EXPIRED" | "CANCELLED";
export const QUOTATION_STATUS: Labelled<QuotationStatus> = {
  DRAFT: { label: "Draft", tone: "slate" }, PENDING_APPROVAL: { label: "Waiting for approval", tone: "amber" },
  APPROVED: { label: "Approved to send", tone: "blue" }, SENT: { label: "Sent", tone: "violet" },
  ACCEPTED: { label: "Accepted", tone: "green" }, DECLINED: { label: "Declined", tone: "red" },
  EXPIRED: { label: "Expired", tone: "brown" }, CANCELLED: { label: "Cancelled", tone: "neutral" },
};
export interface QuotationLine { id?: number; position?: number; description: string; sac_code: string; quantity: string; unit: string; rate: string; amount?: string }
export interface PlanRow { label: string; kind: string; percent: string }
export interface QuotationRow {
  id: number; number: string; title: string; revision: number; previous: { id: number; number: string } | null;
  status: QuotationStatus; lead: { id: number; code: string; name: string; company: string } | null; lead_id: number | null;
  client: Mini | null; client_id: number | null; contact: Mini | null; contact_id: number | null;
  project: { id: number; name: string; key: string } | null; department: { id: number; name: string; code: string } | null;
  department_id: number | null; business_unit: Mini | null; business_unit_id: number | null; owner: UserMini | null;
  issue_date: string; valid_until: string | null; currency: string; subtotal: string; discount: string; taxable: string;
  tax_rate: string; tax_amount: string; total: string; sent_at: string | null; decided_at: string | null;
  decision_note: string; approval_id: number | null; is_expired: boolean; can_edit: boolean; version: number;
  created_at: string; updated_at: string;
}
export interface Quotation extends QuotationRow { lines: QuotationLine[]; payment_plan: PlanRow[]; terms: string; notes: string }

export type ContractStatus = "DRAFT" | "PENDING_APPROVAL" | "APPROVED" | "ACTIVE" | "COMPLETED" | "TERMINATED" | "EXPIRED";
export const CONTRACT_STATUS: Labelled<ContractStatus> = {
  DRAFT: { label: "Draft", tone: "slate" }, PENDING_APPROVAL: { label: "Waiting for approval", tone: "amber" },
  APPROVED: { label: "Awaiting signature", tone: "blue" }, ACTIVE: { label: "Active", tone: "green" },
  COMPLETED: { label: "Completed", tone: "neutral" }, TERMINATED: { label: "Terminated", tone: "red" },
  EXPIRED: { label: "Expired", tone: "brown" },
};
export const CONTRACT_KIND: Record<string, string> = {
  DEVELOPMENT: "Project / development", MAINTENANCE: "Maintenance (AMC)", SUPPORT: "Support", RETAINER: "Retainer",
};
export interface Contract {
  id: number; number: string; title: string; kind: string; status: ContractStatus; client: Mini | null; client_id: number;
  project: { id: number; name: string; key: string } | null; project_id: number | null;
  quotation: { id: number; number: string; title: string } | null; quotation_id: number | null;
  department: { id: number; name: string; code: string } | null; department_id: number | null; business_unit: Mini | null;
  business_unit_id: number | null; owner: UserMini | null; value: string; currency: string; start_date: string | null;
  end_date: string | null; signed_on: string | null; client_signatory: string; payment_terms: string; scope: string;
  sla_policy: Mini | null; sla_policy_id: number | null; support_hours_per_month: string | null; ended_on: string | null;
  end_reason: string; approval_id: number | null; is_current: boolean; ticket_count: number; can_edit: boolean;
  version: number; created_at: string; updated_at: string;
}

// ------------------------------------------------------------------ support
export type TicketPriority = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
export const TICKET_PRIORITY: Record<TicketPriority, { label: string; tone: Tone; code: string }> = {
  CRITICAL: { label: "Critical", tone: "red", code: "P1" }, HIGH: { label: "High", tone: "orange", code: "P2" },
  MEDIUM: { label: "Medium", tone: "amber", code: "P3" }, LOW: { label: "Low", tone: "slate", code: "P4" },
};
export type TicketStatus = "NEW" | "IN_PROGRESS" | "WAITING" | "RESOLVED" | "CLOSED";
export const TICKET_STATUS: Labelled<TicketStatus> = {
  NEW: { label: "New", tone: "violet" }, IN_PROGRESS: { label: "In progress", tone: "blue" },
  WAITING: { label: "Waiting on client", tone: "amber" }, RESOLVED: { label: "Resolved", tone: "green" },
  CLOSED: { label: "Closed", tone: "neutral" },
};
export const TICKET_CATEGORY: Record<string, string> = {
  INCIDENT: "Incident / outage", BUG: "Bug", CHANGE: "Change request", QUESTION: "Question / how-to", MAINTENANCE: "Maintenance",
};
export const TICKET_CHANNEL: Record<string, string> = {
  EMAIL: "Email", PHONE: "Phone", WHATSAPP: "WhatsApp", PORTAL: "Client portal", INTERNAL: "Raised internally",
};
export type SlaState = "met" | "breached" | "running" | "paused" | "none";
export interface SlaClock { state: SlaState; minutes_left: number | null }
export interface Ticket {
  id: number; number: string; subject: string; description: string; client: Mini | null;
  project: { id: number; name: string; key: string } | null; contract: { id: number; number: string; title: string } | null;
  priority: TicketPriority; category: string; channel: string; status: TicketStatus; requester_name: string;
  requester_email: string; requester_phone: string; assignee: UserMini | null; owner: UserMini | null;
  department: { id: number; name: string; code: string } | null; sla_policy: Mini | null;
  first_response_due_at: string | null; resolution_due_at: string | null; first_responded_at: string | null;
  resolved_at: string | null; closed_at: string | null; response_breached_at: string | null;
  resolution_breached_at: string | null; paused_at: string | null; paused_minutes: number; csat: number | null;
  csat_comment: string; issue: { id: number; code: string; status: IssueStatus; project_id: number } | null;
  sla: { response: SlaClock; resolution: SlaClock }; permissions: { edit: boolean; assign: boolean; raise_bug: boolean };
  created_at: string; updated_at: string;
}
export interface TicketReply { id: number; author: UserMini | null; kind: "PUBLIC" | "INTERNAL" | "EVENT"; body: string; created_at: string }
export interface TicketSummary {
  open: number; unassigned: number; mine: number; breached: number; waiting: number; by_priority: Partial<Record<TicketPriority, number>>;
  last_30_days: { created: number; resolved: number; resolution_sla_met: number | null; avg_first_response_minutes: number | null; csat: number | null };
}
export interface SlaPolicy {
  id: number; name: string; description: string; department: Mini | null; department_id: number | null; is_default: boolean;
  working_hours_only: boolean; targets: Record<TicketPriority, { response: number; resolution: number }>; is_active: boolean;
  created_at: string;
}

/** "2h 15m left", "40m late" for an SLA clock. */
export function slaText(c: SlaClock): string {
  if (c.state === "met") return "Met";
  if (c.state === "none") return "—";
  if (c.minutes_left == null) return c.state === "breached" ? "Missed" : "";
  const m = Math.abs(c.minutes_left);
  const t = m >= 1440 ? `${Math.floor(m / 1440)}d ${Math.floor((m % 1440) / 60)}h` : m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`;
  if (c.state === "paused") return `Paused · ${t} left`;
  return c.minutes_left < 0 ? `${t} late` : `${t} left`;
}
export function slaTone(c: SlaClock): Tone {
  return c.state === "breached" ? "red" : c.state === "met" ? "green" : c.state === "paused" ? "amber"
    : c.minutes_left != null && c.minutes_left < 120 ? "orange" : "slate";
}

/** Minutes → "30m", "4h", "2d 3h" (working or calendar time, per the policy). */
export function fmtSla(min: number) {
  if (min < 60) return `${min}m`;
  if (min < 1440 || min % 60) return min % 60 ? `${Math.floor(min / 60)}h ${min % 60}m` : `${min / 60}h`;
  return `${Math.floor(min / 1440)}d${min % 1440 ? ` ${Math.round((min % 1440) / 60)}h` : ""}`;
}
