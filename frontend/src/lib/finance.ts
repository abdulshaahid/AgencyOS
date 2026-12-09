/** Stage 4 finance types (ledger, invoices, receipts, bills, payments, budgets, commissions, payment links). */
import type { Tone } from "./meta";
import type { UserMini } from "./types";

type Labelled<K extends string> = Record<K, { label: string; tone: Tone }>;
export type Ref = { id: number; name: string; code?: string } | null;

export type AccountType = "ASSET" | "LIABILITY" | "EQUITY" | "INCOME" | "EXPENSE";
export const ACCOUNT_TYPE: Record<AccountType, string> = {
  ASSET: "Assets", LIABILITY: "Liabilities", EQUITY: "Equity", INCOME: "Income", EXPENSE: "Expenses",
};
export interface Account {
  id: number; code: string; name: string; type: AccountType; kind: string; group: string; parent_id: number | null;
  system_key: string; department_id: number | null; description: string; bank_name: string; account_last4: string;
  ifsc: string; custodian: UserMini | null; is_active: boolean; balance: string | null;
}

export interface JournalLine {
  id: number; account: { id: number; code: string; name: string; type: AccountType }; debit: string; credit: string;
  department: Ref; party_type: string; party_id: number | null; party_name: string; description: string;
}
export type JournalStatus = "DRAFT" | "POSTED";
export const JOURNAL_STATUS: Labelled<JournalStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, POSTED: { label: "Posted", tone: "green" },
};
export const ENTRY_KIND: Record<string, string> = {
  JOURNAL: "Journal", OPENING: "Opening balance", INVOICE: "Sales invoice", CREDIT_NOTE: "Credit note",
  DEBIT_NOTE: "Debit note", RECEIPT: "Receipt", BILL: "Supplier bill", PAYMENT: "Payment voucher", REFUND: "Refund",
  EXPENSE: "Expense", PAYROLL: "Payroll", TRANSFER: "Contra / transfer", ADJUSTMENT: "Adjustment", REVERSAL: "Reversal",
};
/** Kinds a person can write by hand. */
export const MANUAL_KINDS = ["JOURNAL", "ADJUSTMENT", "OPENING", "TRANSFER"] as const;
export interface Journal {
  id: number; number: string; date: string; kind: string; status: JournalStatus; narration: string; total: string;
  posted_at: string | null; posted_by: UserMini | null; created_by: UserMini | null; department: Ref; business_unit: Ref;
  reverses: { id: number; number: string } | null; reversed_by: { id: number; number: string } | null; reason: string;
  source_type: string; source_label: string; source_link: string; approval_id: number | null; lines: JournalLine[] | null;
  created_at: string;
}

export type InvoiceStatus = "DRAFT" | "ISSUED" | "PARTIAL" | "PAID" | "CANCELLED";
export const INVOICE_STATUS: Labelled<InvoiceStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, ISSUED: { label: "Issued", tone: "blue" },
  PARTIAL: { label: "Part paid", tone: "orange" }, PAID: { label: "Paid", tone: "green" },
  CANCELLED: { label: "Cancelled", tone: "red" },
};
export const INVOICE_KIND: Record<string, string> = { INVOICE: "Tax invoice", CREDIT_NOTE: "Credit note", DEBIT_NOTE: "Debit note" };
export interface InvoiceLine {
  id: number; item_id: number | null; description: string; hsn_sac: string; quantity: string; rate: string; discount: string;
  taxable_value: string; tax_rate: string; cgst: string; sgst: string; igst: string; amount: string;
  income_account: { id: number; code: string; name: string };
}
export interface Invoice {
  id: number; kind: string; number: string; status: InvoiceStatus; date: string; due_date: string | null;
  against: { id: number; number: string } | null; client: { id: number; name: string } | null;
  contact: { id: number; name: string } | null; bill_to_name: string; bill_to_address: string; bill_to_gstin: string;
  bill_to_email: string; place_of_supply: string; reverse_charge: boolean; subtotal: string; discount: string;
  taxable_value: string; cgst: string; sgst: string; igst: string; round_off: string; total: string; paid_amount: string;
  balance: string; notes: string; terms: string; source_label: string; department: Ref; business_unit: Ref;
  owner: UserMini | null; journal: { id: number; number: string } | null; issued_at: string | null; cancelled_reason: string;
  payment_link_url: string; reminders_sent: number; last_reminder_on: string | null; lines: InvoiceLine[] | null;
  allocations: { receipt_id: number; number: string; date: string; amount: string; cancelled: boolean }[] | null;
  overdue_days: number; created_at: string;
}

export const RECEIPT_MODE: Record<string, string> = {
  CASH: "Cash", UPI: "UPI", BANK: "Bank transfer", CHEQUE: "Cheque", CARD: "Card", ONLINE: "Online (payment link)",
};
export interface Receipt {
  id: number; number: string; date: string; client_id: number | null; contact_id: number | null; party_name: string;
  amount: string; tds_deducted: string; mode: string; deposit_to: { id: number; name: string }; reference: string;
  notes: string; journal: { id: number; number: string } | null; is_cancelled: boolean;
  allocations: { invoice_id: number; number: string; amount: string }[]; department: Ref; business_unit: Ref;
  created_by: UserMini | null; created_at: string;
}

export interface Vendor {
  id: number; name: string; gstin: string; pan: string; state_code: string; email: string; phone: string; address: string;
  tds_section: string; tds_rate: string; expense_account_id: number | null; has_bank_details: boolean; is_active: boolean;
  department: Ref; business_unit: Ref; outstanding: string | null; version: number; created_at: string;
}
export type BillStatus = "DRAFT" | "PENDING" | "APPROVED" | "PARTIAL" | "PAID" | "REJECTED" | "CANCELLED";
export const BILL_STATUS: Labelled<BillStatus> = {
  DRAFT: { label: "Draft", tone: "neutral" }, PENDING: { label: "Awaiting approval", tone: "amber" },
  APPROVED: { label: "Approved", tone: "blue" }, PARTIAL: { label: "Part paid", tone: "orange" },
  PAID: { label: "Paid", tone: "green" }, REJECTED: { label: "Rejected", tone: "red" }, CANCELLED: { label: "Cancelled", tone: "red" },
};
export interface Bill {
  id: number; number: string; vendor: { id: number; name: string; gstin: string }; vendor_ref: string; date: string;
  due_date: string | null; place_of_supply: string; status: BillStatus; taxable_value: string; cgst: string; sgst: string;
  igst: string; total: string; tds_section: string; tds_rate: string; tds_amount: string; payable: string; paid_amount: string;
  balance: string; notes: string; approval_id: number | null; journal: { id: number; number: string } | null;
  lines: { id: number; description: string; hsn_sac: string; account: { id: number; code: string; name: string }; amount: string; tax_rate: string; itc_eligible: boolean }[] | null;
  payments: { payment_id: number; number: string; date: string; amount: string; status: string }[] | null;
  department: Ref; business_unit: Ref; created_by: UserMini | null; created_at: string;
}

export const PAYMENT_KIND: Record<string, string> = { VENDOR: "Supplier payment", EXPENSE: "Direct expense", REFUND: "Customer refund", TRANSFER: "Transfer between accounts" };
export const PAYMENT_STATUS: Labelled<"PENDING" | "POSTED" | "REJECTED" | "CANCELLED"> = {
  PENDING: { label: "Awaiting approval", tone: "amber" }, POSTED: { label: "Paid", tone: "green" },
  REJECTED: { label: "Rejected", tone: "red" }, CANCELLED: { label: "Cancelled", tone: "neutral" },
};
export interface Payment {
  id: number; number: string; kind: string; status: string; date: string; vendor: { id: number; name: string } | null;
  payee: string; amount: string; pay_from: { id: number; name: string }; expense_account: { id: number; code: string; name: string } | null;
  mode: string; reference: string; notes: string; approval_id: number | null; journal: { id: number; number: string } | null;
  allocations: { bill_id: number | null; invoice_id: number | null; number: string; amount: string }[];
  department: Ref; business_unit: Ref; created_by: UserMini | null; created_at: string;
}

export interface Budget {
  id: number; financial_year: string; account: { id: number; code: string; name: string; type: AccountType };
  months: string[]; amount: string; notes: string; department: Ref; business_unit: Ref;
}

export interface Period {
  id: number; start: string; end: string; status: "OPEN" | "CLOSED"; closed_at: string | null; closed_by: UserMini | null;
  note: string; entries: number;
}

export interface FinanceSummary {
  year: { revenue: string; expenses: string; net_profit: string; cash_and_bank: string; receivables: string; payables: string; salary_payable: string };
  month: string;
  cash: { id: number; code: string; name: string; bank_name: string; account_last4: string; balance: string }[];
  overdue_invoices: number; overdue_amount: string; draft_invoices: number; bills_awaiting_approval: number;
  bills_due_week: number; company_wide: boolean;
}

// ---- statements
export interface StatementRow { id: number; code: string; name: string; amount: string; departments?: Record<string, string> }
export interface StatementGroup { name: string; rows: StatementRow[]; total: string }
export interface ProfitAndLoss {
  start: string; end: string; income: { groups: StatementGroup[]; total: string }; expenses: { groups: StatementGroup[]; total: string };
  net_profit: string; departments?: { id: number; name: string; code: string; income: string; expenses: string; net: string }[];
}
export interface BalanceSheet {
  end: string; balanced: boolean; assets: { groups: StatementGroup[]; total: string };
  liabilities: { groups: StatementGroup[]; total: string }; equity: { groups: StatementGroup[]; total: string };
}
export interface TrialBalance {
  start: string | null; end: string; balanced: boolean; total_debit: string; total_credit: string;
  rows: { id: number; code: string; name: string; type: AccountType; debit: string; credit: string }[];
}
export interface Ageing {
  on: string; buckets: { key: string; label: string }[]; total: string; totals: Record<string, string>;
  parties: ({ id: number; name: string; total: string } & Record<string, string | number>)[];
}
export interface CashFlow {
  start: string; end: string; opening: string; net_change: string; closing: string;
  sections: { name: string; net: string; rows: { key: string; label: string; in: string; out: string; net: string }[] }[];
}
export interface Collections {
  start: string; end: string; collected: string; due: string; efficiency: number | null;
  by_department: { id: number; name: string; amount: string }[]; by_source: { label: string; amount: string }[];
  by_account: { label: string; amount: string }[];
}
export interface BudgetVsActual {
  financial_year: string; upto: string; totals: Record<string, string>;
  rows: { id: number; account: { code: string; name: string; type: AccountType }; department: string; annual: string; to_date: string; actual: string; variance: string; used_percent: number | null; favourable: boolean }[];
}
export interface Gstr3b {
  start: string; end: string; outward_taxable: string; output_tax: Record<string, string>; itc: Record<string, string>;
  net_payable: Record<string, string>; carry_forward: Record<string, string>; tds_payable: string; note: string;
}
export interface AccountLedger {
  account: { id: number; code: string; name: string; type: AccountType }; start: string; end: string; opening: string;
  closing: string; debit_normal: boolean;
  rows: { entry_id: number; number: string; date: string; kind: string; narration: string; party: string; department: string; debit: string; credit: string; balance: string; source_link: string }[];
}

// ---- payment links & commissions
export type LinkStatus = "CREATED" | "PAID" | "CANCELLED" | "EXPIRED";
export const LINK_STATUS: Labelled<LinkStatus> = {
  CREATED: { label: "Waiting for payment", tone: "blue" }, PAID: { label: "Paid", tone: "green" },
  CANCELLED: { label: "Cancelled", tone: "neutral" }, EXPIRED: { label: "Expired", tone: "neutral" },
};
export interface PaymentLink {
  id: number; kind: "INVOICE" | "INSTALMENT"; invoice: number | null; installment: number | null; amount: string;
  description: string; customer_name: string; customer_email: string; provider: string; url: string; status: LinkStatus;
  status_label: string; expires_at: string | null; paid_at: string | null; provider_payment_id: string; receipt: number | null;
  fee_payment: number | null; error: string; created_at: string;
}

export type CommissionStatus = "ACCRUED" | "APPROVED" | "PAID" | "CANCELLED";
export const COMMISSION_STATUS: Labelled<CommissionStatus> = {
  ACCRUED: { label: "Accrued", tone: "amber" }, APPROVED: { label: "Approved", tone: "blue" },
  PAID: { label: "Paid", tone: "green" }, CANCELLED: { label: "Cancelled", tone: "neutral" },
};
export interface Commission {
  id: number; earner: "STAFF" | "PARTNER"; user: number | null; partner: number | null; earner_name: string; plan: number | null;
  plan_name: string | null; source_type: string; source_id: number; source_label: string; source_link: string; date: string;
  department: number | null; department_name: string | null; base_amount: string; rate: string; amount: string;
  status: CommissionStatus; status_label: string; approved_at: string | null; paid_on: string | null; journal: number | null;
  payment_journal: number | null; note: string;
}
export interface CommissionPlan {
  id: number; name: string; department: number | null; department_name: string | null; business_unit: number | null;
  business_unit_name: string | null; basis: "ALL" | "INVOICES" | "FEES"; rate: string; min_amount: string;
  effective_from: string; effective_to: string | null; is_active: boolean; created_at: string;
}
export const PLAN_BASIS: Record<CommissionPlan["basis"], string> = { ALL: "All collections", INVOICES: "Customer invoices", FEES: "Student fees" };
export interface Partner {
  id: number; name: string; kind: string; email: string; phone: string; department: number | null; rate: string;
  is_active: boolean; notes: string; owner: number | null; owner_name: string | null; referrals: number; created_at: string;
}
export const PARTNER_KIND: Record<string, string> = { REFERRER: "Referrer", AGENT: "Agent", SUB_AGENT: "Sub-agent", ALUMNUS: "Alumni referral" };
export interface Referral {
  id: number; partner: number; partner_name: string; contact: number; contact_name: string; lead: number | null;
  department: number | null; note: string; created_at: string;
}

/** Signed amount helper: "-1200.00" → negative number. */
export const num = (v: string | number | null | undefined) => (v === null || v === undefined || v === "" ? 0 : Number(v));
