import type {
  AttendanceStatus, ClientStatus, LeaveStatus, LeaveType, Priority, ProjectStatus, Role, TaskStatus, TimesheetStatus,
} from "./types";

export type Tone = "neutral" | "slate" | "brown" | "blue" | "violet" | "pink" | "amber" | "orange" | "green" | "red";

export const TASK_STATUS: Record<TaskStatus, { label: string; tone: Tone }> = {
  BACKLOG: { label: "Backlog", tone: "neutral" },
  TODO: { label: "To do", tone: "slate" },
  IN_PROGRESS: { label: "In progress", tone: "blue" },
  IN_REVIEW: { label: "In review", tone: "violet" },
  CHANGES_REQUESTED: { label: "Changes requested", tone: "orange" },
  DONE: { label: "Done", tone: "green" },
};
export const TASK_STATUS_ORDER: TaskStatus[] = ["BACKLOG", "TODO", "IN_PROGRESS", "IN_REVIEW", "CHANGES_REQUESTED", "DONE"];

export const PRIORITY: Record<Priority, { label: string; tone: Tone; rank: number }> = {
  URGENT: { label: "Urgent", tone: "red", rank: 0 },
  HIGH: { label: "High", tone: "orange", rank: 1 },
  MEDIUM: { label: "Medium", tone: "amber", rank: 2 },
  LOW: { label: "Low", tone: "slate", rank: 3 },
};

export const PROJECT_STATUS: Record<ProjectStatus, { label: string; tone: Tone }> = {
  PLANNING: { label: "Planning", tone: "neutral" },
  ACTIVE: { label: "Active", tone: "blue" },
  ON_HOLD: { label: "On hold", tone: "amber" },
  COMPLETED: { label: "Completed", tone: "green" },
  CANCELLED: { label: "Cancelled", tone: "red" },
};

export const CLIENT_STATUS: Record<ClientStatus, { label: string; tone: Tone }> = {
  LEAD: { label: "Lead", tone: "violet" },
  ACTIVE: { label: "Active", tone: "green" },
  PAUSED: { label: "Paused", tone: "amber" },
  CHURNED: { label: "Churned", tone: "brown" },
};

export const TIMESHEET_STATUS: Record<TimesheetStatus, { label: string; tone: Tone }> = {
  DRAFT: { label: "Draft", tone: "slate" },
  SUBMITTED: { label: "Awaiting approval", tone: "amber" },
  APPROVED: { label: "Approved", tone: "green" },
  REJECTED: { label: "Returned", tone: "orange" },
};

export const ATTENDANCE_STATUS: Record<AttendanceStatus | "NOT_IN", { label: string; tone: Tone }> = {
  PRESENT: { label: "Present", tone: "green" },
  LATE: { label: "Late", tone: "amber" },
  HALF_DAY: { label: "Half day", tone: "orange" },
  ABSENT: { label: "Absent", tone: "red" },
  ON_LEAVE: { label: "On leave", tone: "blue" },
  NOT_IN: { label: "Not checked in", tone: "slate" },
};

export const LEAVE_TYPE: Record<LeaveType, string> = {
  ANNUAL: "Annual", SICK: "Sick", CASUAL: "Casual", UNPAID: "Unpaid",
};

export const LEAVE_STATUS: Record<LeaveStatus, { label: string; tone: Tone }> = {
  PENDING: { label: "Pending", tone: "amber" },
  APPROVED: { label: "Approved", tone: "green" },
  REJECTED: { label: "Declined", tone: "red" },
  CANCELLED: { label: "Cancelled", tone: "slate" },
};

/** Tag colour for a role code. Roles are configurable, so unknown codes fall back to gray. */
const ROLE_TONES: Record<string, Tone> = {
  administrator: "red", ceo: "red", coo: "orange", director: "brown",
  central_sales_head: "orange", finance_head: "orange", department_head: "violet",
  team_leader: "blue", project_manager: "blue", hr_executive: "pink", accounts_executive: "amber",
  sales_executive: "green", counsellor: "green", recruitment_executive: "green", trainer: "green",
  developer: "slate", employee: "neutral",
};
export function roleTone(code?: Role | null): Tone {
  return (code && ROLE_TONES[code]) || "neutral";
}

export const SCOPE_LABEL: Record<string, string> = {
  own: "Own records", team: "Team", business_unit: "Business unit", department: "Department", all: "Organisation",
};

export const EMPLOYMENT_TYPE = {
  FULL_TIME: "Full-time", PART_TIME: "Part-time", CONTRACT: "Contract", INTERN: "Intern",
} as const;

export const PROJECT_COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"];
