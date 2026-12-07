export type Role = "ADMIN" | "HR" | "MANAGER" | "EMPLOYEE";

export interface Paginated<T> {
  count: number;
  page: number;
  pages: number;
  results: T[];
}

export interface UserMini {
  id: number;
  full_name: string;
  initials: string;
  email: string;
  job_title: string;
  role: Role;
}

export interface DepartmentMini {
  id: number;
  name: string;
  code: string;
}

export interface User extends UserMini {
  first_name: string;
  last_name: string;
  employee_code: string | null;
  phone: string;
  department: DepartmentMini | null;
  manager: UserMini | null;
  employment_type: "FULL_TIME" | "PART_TIME" | "CONTRACT" | "INTERN";
  hourly_cost?: string;
  weekly_capacity_hours: number;
  joined_on: string;
  is_active: boolean;
  last_login: string | null;
  direct_report_count: number | null;
}

export type Capability =
  | "manage_users"
  | "manage_departments"
  | "view_clients"
  | "manage_clients"
  | "view_projects"
  | "create_projects"
  | "log_time"
  | "approve_timesheets"
  | "approve_leave"
  | "view_team_attendance"
  | "edit_attendance"
  | "view_reports"
  | "view_audit_log";

export interface Me extends User {
  capabilities: Record<Capability, boolean>;
  is_people_manager: boolean;
}

export interface Department extends DepartmentMini {
  description: string;
  head: UserMini | null;
  is_active: boolean;
  member_count: number;
  project_count: number;
}

export type ClientStatus = "LEAD" | "ACTIVE" | "PAUSED" | "CHURNED";
export interface Client {
  id: number;
  name: string;
  industry: string;
  status: ClientStatus;
  contact_name: string;
  contact_email: string;
  contact_phone: string;
  website: string;
  address: string;
  notes: string;
  account_manager: UserMini | null;
  monthly_retainer: string;
  project_count: number;
  active_project_count: number;
  logged_minutes: number;
  can_edit: boolean;
  created_at: string;
}

export type Priority = "LOW" | "MEDIUM" | "HIGH" | "URGENT";
export type ProjectStatus = "PLANNING" | "ACTIVE" | "ON_HOLD" | "COMPLETED" | "CANCELLED";

export interface ProjectMini {
  id: number;
  name: string;
  key: string;
  color: string;
}

export interface Project extends ProjectMini {
  description: string;
  client: { id: number; name: string };
  department: DepartmentMini | null;
  manager: UserMini;
  members: UserMini[];
  status: ProjectStatus;
  priority: Priority;
  start_date: string | null;
  due_date: string | null;
  budget_hours: string;
  billable: boolean;
  task_total: number;
  task_done: number;
  task_in_review: number;
  task_overdue: number;
  logged_minutes: number;
  can_manage: boolean;
  created_at: string;
  updated_at: string;
}

export type TaskStatus = "BACKLOG" | "TODO" | "IN_PROGRESS" | "IN_REVIEW" | "CHANGES_REQUESTED" | "DONE";

export interface Task {
  id: number;
  code: string;
  number: number;
  project: ProjectMini;
  title: string;
  status: TaskStatus;
  priority: Priority;
  assignee: UserMini | null;
  due_date: string | null;
  estimate_hours: string | null;
  labels: string[];
  position: number;
  checklist_total: number;
  checklist_done: number;
  comment_count: number;
  logged_minutes: number;
  is_overdue: boolean;
  updated_at: string;
}

export interface ChecklistItem {
  id: number;
  title: string;
  is_done: boolean;
  position: number;
}

export interface TaskDetail extends Task {
  description: string;
  reporter: UserMini | null;
  start_date: string | null;
  submitted_at: string | null;
  completed_at: string | null;
  created_at: string;
  checklist: ChecklistItem[];
  permissions: {
    edit: boolean;
    edit_all: boolean;
    delete: boolean;
    comment: boolean;
    review: boolean;
    log_time: boolean;
    transitions: TaskStatus[];
  };
}

export interface Comment {
  id: number;
  author: UserMini;
  kind: "COMMENT" | "REVIEW";
  body: string;
  created_at: string;
  edited_at: string | null;
  can_edit: boolean;
}

export interface Activity {
  id: number;
  actor: UserMini | null;
  verb: string;
  target_type: string;
  target_id: number;
  target_label: string;
  project: number | null;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface TimeEntry {
  id: number;
  user: UserMini;
  project: ProjectMini;
  task: { id: number; code: string; title: string } | null;
  date: string;
  minutes: number;
  description: string;
  billable: boolean;
  is_locked: boolean;
  created_at: string;
}

export type TimesheetStatus = "DRAFT" | "SUBMITTED" | "APPROVED" | "REJECTED";
export interface Timesheet {
  id: number;
  user: UserMini;
  week_start: string;
  week_end: string;
  status: TimesheetStatus;
  submitted_at: string | null;
  reviewer: UserMini | null;
  reviewed_at: string | null;
  review_note: string;
  total_minutes: number;
  billable_minutes: number;
  can_review: boolean;
}

export interface TimesheetWeek {
  timesheet: Timesheet;
  entries: TimeEntry[];
  days: { date: string; minutes: number }[];
  projects: { project: ProjectMini; minutes: number; days: Record<string, number> }[];
  capacity_minutes: number;
  can_edit: boolean;
}

export type AttendanceStatus = "PRESENT" | "LATE" | "HALF_DAY" | "ABSENT" | "ON_LEAVE";
export interface AttendanceRecord {
  id: number;
  user: UserMini;
  date: string;
  check_in: string | null;
  check_out: string | null;
  status: AttendanceStatus;
  mode: "OFFICE" | "REMOTE";
  note: string;
  worked_minutes: number;
  edited_by: UserMini | null;
  updated_at: string;
}

export type LeaveType = "ANNUAL" | "SICK" | "CASUAL" | "UNPAID";
export type LeaveStatus = "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";
export interface LeaveRequest {
  id: number;
  user: UserMini;
  leave_type: LeaveType;
  start_date: string;
  end_date: string;
  half_day: boolean;
  days: string;
  reason: string;
  status: LeaveStatus;
  reviewer: UserMini | null;
  reviewed_at: string | null;
  review_note: string;
  can_review: boolean;
  can_cancel: boolean;
  created_at: string;
}

export interface LeaveBalance {
  type: LeaveType;
  label: string;
  allowance: number;
  used: number;
  pending: number;
  remaining: number | null;
}

export interface Notification {
  id: number;
  actor: UserMini | null;
  kind: string;
  title: string;
  body: string;
  link: string;
  is_read: boolean;
  created_at: string;
}
