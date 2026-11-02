# Agency OS

> **Agency OS** is an internal operations and workforce management platform designed for digital marketing and software development companies. Inspired by **Notion's workspace philosophy**, it unites employee management, department oversight, client accounts, project sprints, a dnd-kit Kanban board, manual work-hour logging, weekly timesheet approvals, attendance tracking, and executive operational reporting into a single cohesive workspace.

---

## 🌟 Key Modules & Capabilities

1. **Role-Based Workspaces & Dashboards**:
   - **Administrator**: Company-wide oversight, cross-department workload, client allocation charts, and full CRUD.
   - **Manager**: Scoped team management, deliverable review queue, pending timesheets, and capacity oversight.
   - **Employee**: Distraction-free daily focus dashboard, 1-click check-in/out, assigned in-flight tasks, and quick work logging.

2. **Notion-Inspired Kanban Board**:
   - Built with `@dnd-kit/core` and `@dnd-kit/sortable`.
   - 6 workflow columns: `Backlog`, `Assigned`, `In Progress`, `Under Review`, `Revision Required`, `Completed`.
   - Drag-and-drop with optimistic UI updates and persistent database synchronization.
   - Inline creation directly from any column (`+ Add Task`).
   - Multiple workspace views: **Board (Kanban)**, **Database Table**, and **Calendar View** sharing the exact same underlying task records.

3. **Task Detail Drawer & Approval Engine**:
   - Contextual slide-out panel on desktop and responsive modal on mobile.
   - Inline property editing (status, priority, due date, estimated hours, assignees).
   - Interactive checklist items with instant progress ratio calculation.
   - Manager-based approval workflow: Employees submit completed work for review; managers review deliverables and either approve or request revisions with comments.

4. **Manual Work Logging & Timesheets**:
   - Strictly **manual time recording** (zero invasive surveillance or live timers).
   - Only authorized, assigned tasks are available for work logging.
   - Weekly timesheet grouping (`Draft` → `Submitted` → `Approved` / `Revision Required`).
   - Approved timesheets become locked against ordinary modifications.

5. **Attendance & Leave Management**:
   - Independent attendance system with server-generated timestamps.
   - Check-in, check-out, duration calculation, and late arrival detection.
   - Leave requests (`Casual`, `Sick`, `Annual`, `Unpaid`) with managerial review.

6. **Executive Reports & Analytics**:
   - Real-time calculations computed from database records: employee hours (approved vs pending), project completion velocity, client hours, and department workloads.
   - Built-in CSV export for external spreadsheet workflows.

7. **In-App Notification Center**:
   - Instant notifications for task assignments, deliverable review requests, timesheet decisions, and leave approvals.

---

## 🛠️ Technology Stack

- **Framework**: Next.js 16 (App Router)
- **UI & State**: React 19, TypeScript (strict mode), Tailwind CSS, Lucide React icons
- **Database & ORM**: PostgreSQL, Prisma ORM 6
- **Interaction Libraries**: `@dnd-kit/core`, `@dnd-kit/sortable`, `@tanstack/react-table`, `recharts`, `date-fns`
- **Authentication**: Custom secure Session & JWT handling (`jose`, `bcryptjs`, HttpOnly SameSite cookies)

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- Node.js `v20+` or `v22+`
- pnpm `v10+`
- Docker (for PostgreSQL container)

### 2. Database Setup
A dedicated PostgreSQL instance runs via Docker:
```bash
docker run --name agencyos-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=agencyos -p 5435:5432 -d postgres:16-alpine
```

### 3. Environment Variables
Create a `.env` file in the root directory:
```env
DATABASE_URL="postgresql://postgres:postgres@localhost:5435/agencyos?schema=public"
JWT_SECRET="agency-os-super-secret-jwt-key-2026-production-ready-secure"
NEXT_PUBLIC_APP_URL="http://localhost:3005"
PORT=3005
```

### 4. Database Migration & Seed
Run Prisma to apply schema migrations and populate realistic seed data:
```bash
# Push schema to PostgreSQL and generate client
npx prisma db push
npx prisma generate

# Seed 1 Admin, 2 Managers, 8 Employees, 6 Departments, 5 Clients, 7 Projects, 32 Tasks, Logs & Attendance
pnpm seed
```

### 5. Start the Application
```bash
# Build for production
pnpm build

# Start production server on port 3005
pnpm start
```
Open **[http://localhost:3005](http://localhost:3005)** in your browser.

---

## 🔑 Demo Login Credentials

All seed accounts use the default password: **`password123`**

| Role | Name | Email | Designation & Scope |
| :--- | :--- | :--- | :--- |
| **Administrator** | Marcus Vance | `admin@agencyos.internal` | Founder & MD (Company-wide full CRUD) |
| **Manager** | Sarah Chen | `sarah.manager@agencyos.internal` | Head of Engineering (Team scope & approvals) |
| **Manager** | David Ross | `david.manager@agencyos.internal` | Creative & Marketing Director |
| **Employee** | Alex Rivera | `alex.rivera@agencyos.internal` | Senior Frontend Engineer (Tasks & Logs) |
| **Employee** | Elena Rostova | `elena.rostova@agencyos.internal` | Backend & Cloud Engineer |
| **Employee** | Liam O'Connor | `liam.oconnor@agencyos.internal` | Product Designer |

> **Pro Tip**: The application features a **1-Click Demo Role Switcher** on the login page, sidebar footer, and settings page allowing you to toggle instantly between Administrator, Manager, and Employee modes without re-typing passwords!

---

## 🧪 Verification & Automated Testing

Run the automated test suite to verify end-to-end functionality:
```bash
npx tsx tests/e2e-workflow.test.ts
```
Expected output:
```
==============================================
RESULTS: 26 / 26 tests passed (100%)
==============================================
```
