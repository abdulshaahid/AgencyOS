# Build Prompt: Turn Agency OS into FyndBiz 360

> Paste everything below the line into Claude Code (or another coding agent) from the repository root.
> It is designed to be run **one stage at a time**: the agent stops at the end of each stage so you can review, test and commit before saying "continue with Stage N".
> Keep `FyndBiz_360_Complete_SRS_v1.md` in the repo at `docs/FyndBiz_360_SRS.md` so the agent can read it.

---

## ROLE AND GOAL

You are a senior full-stack engineer extending an existing, working product called **Agency OS** into **FyndBiz 360**, the single CRM and business-management platform for FyndBiz Global, as specified in `docs/FyndBiz_360_SRS.md` (the SRS). Every requirement in the SRS must be implemented, plus the essential production capabilities listed in **Part C** that the SRS omits.

You are **extending, not rewriting**. Reuse what exists, migrate it forward, and keep every existing feature working.

## PART A — WHAT ALREADY EXISTS (read before you change anything)

Read `README.md`, `backend/apps/*`, `frontend/src/app`, `frontend/src/features`, `frontend/src/components` and `frontend/AGENTS.md` first.

| Area | Current state | What the SRS needs instead |
|---|---|---|
| Stack | Django 6 + DRF + PostgreSQL 16 backend; Next.js 16 (App Router) + React 19 + Tailwind 4 + TanStack Query + Radix + dnd-kit + Recharts frontend; Docker Compose | Keep it. Add Redis + Celery, object storage, OpenAPI, JWT for mobile, a mobile app |
| Auth | Django session cookie + CSRF, Next.js proxies `/api/*` | Keep sessions for web; add token auth with refresh rotation for mobile; MFA for privileged users; login history; session revocation |
| Roles | 4 hard-coded roles (`ADMIN/HR/MANAGER/EMPLOYEE`) in `accounts.Role`; capability matrix in `apps/core/capabilities.py` | Configurable RBAC: 16+ roles, custom permissions per module/action, plus record-level and field-level scoping by organisation → department → business unit → team → owner |
| Org structure | Flat `Department` with a head | Organisation → Department → Business Unit (sub-unit) → Team. Academies are business units under their parent departments |
| Clients | `clients.Client` | Contacts (people), Accounts (businesses), with one person linked to many divisions without duplication |
| Projects/Tasks | Projects, tasks (Backlog→Done + Changes requested), checklists, comments, reviews | Becomes the Fynd Tech **IT Project** module, plus milestones, bugs/issues, deliverables, support tickets, profitability |
| Time | Weekly timesheets, time entries, approval | Keep. Feeds project profitability (`time_logs`) |
| Attendance/Leave | Check-in/out, late/half-day, leave balances, approvals | Keep. Extend with shifts, holiday calendars, configurable rules per department |
| Approvals | Timesheet and leave approvals | Generic configurable approval engine (Part B §9) |
| Notifications / Audit | `core.Notification`, `core.ActivityLog`, audit page | Extend into configurable automation rules, multi-channel delivery, immutable audit log |
| Reports | Reports page + CSV export | Full reporting/BI layer, KPI engine, role dashboards |
| UI | Notion design language (see below) | Keep it for every new screen |

**Absent today (must be built):** leads, pipelines, deals, quotations, contracts, academies/courses/batches/students/fees, recruitment (candidates, employers, vacancies, interviews, placements), finance & accounts (double-entry ledger, invoices, receipts, GST), payroll, central sales & marketing campaigns, KPI/targets, automation rules, integrations, mobile app.

## PART B — THE SRS, AS BUILD REQUIREMENTS

Implement every section of the SRS. The list below is the checklist you must satisfy; the SRS is the authority on detail (pipeline stage lists, mandatory fields, table names, KPIs, acceptance criteria).

### B1. Organisation & access (SRS §2, §4)
- Seed the real structure: FyndBiz Global → 8 departments: FyndAds Digital Marketing (business units: FyndAds Agency, FyndAds Academy), Fynd Tech (IT & Software Solutions, Fynd Tech Academy), FyndBiz Job Consultancy, FyndBiz Abroad Job Consultancy, Study Abroad Consultancy, India Education Consultancy, Central Sales & Marketing, Finance & Accounts.
- Management levels: CEO, COO, Directors/Shareholders, Central Department Heads, Department Heads, Team Leaders, Employees.
- Roles from SRS §4.1 (CEO, COO, Director/Shareholder, Central Sales Head, Finance Head, Department Head, Team Leader, Sales Executive, Counsellor, Recruitment Executive, Trainer, Project Manager, Developer, HR Executive, Accounts Executive, Employee) as **seed data, not code** — admins can create new roles.
- Permissions per module: view, create, edit, delete, export, approve, assign, plus financial visibility, report visibility, department visibility, employee visibility, data transfer. Scope per grant: own / team / business unit / department / all.
- Field-level permissions for sensitive fields (salary, hourly cost, bank details, fees, revenue, ID documents).
- Data visibility rules exactly as SRS §4.3 (e.g. FyndAds Agency team cannot see FyndAds Academy students; Fynd Tech Head sees both IT projects and Fynd Tech Academy).
- Explicit cross-department **record sharing** (share a record with a user/team/department, read or edit, optional expiry) that never grants blanket access.
- Users can hold multiple roles and access multiple departments (`user_roles`, `user_department_access`).
- Migrate the existing 4 roles and `capabilities.py` onto the new engine; `/api/auth/me` must keep returning a capability map the UI uses. Enforce every rule server-side in one place (queryset scoping + object permissions), never only in the UI.

### B2. Core modules (SRS §5, Modules 1–12)
1. **Lead Management**: create, CSV/Excel import with column mapping and preview, source tracking, duplicate detection (phone/email normalised) with merge, auto lead IDs per department (e.g. `FA-L-000123`), assign/reassign with permission + reason, department & business unit, priority, status, notes, call records, communication log, follow-ups, full history, lost reasons (controlled list), conversion. All mandatory fields from SRS Module 1.
2. **Sales & Pipelines**: one pipeline per department/business unit, seeded with all 8 stage lists in SRS Module 2 verbatim; admins can add/rename/reorder/archive stages and set stage probability, required fields per stage and "won/lost" terminal flags. Kanban board (dnd-kit) + table view. Stage history with timestamps and time-in-stage.
3. **Follow-ups & Activities**: calls, meetings, emails, WhatsApp records, personal and department tasks, overdue alerts, daily planner, activity history, completion reports. Rule: every active lead must have a next action and next follow-up date (enforce on save). First-contact SLA (default 30 min in working hours, configurable per department, working-hours calendar aware).
4. **Customers & Contacts**: contact profiles, business accounts, student/candidate/employer profiles, communication history, past purchases/services, outstanding balance, feedback, documents. One person ↔ many division relationships with separate per-division transactions and visibility.
5. **Academy Management** (two independent academies): courses, categories, modules, fees, duration, trainers, students, registration, batches, allocation, attendance, timetable, assignments, assessments, exam results, certificates (PDF with verification code/QR), fees, instalments, refunds, performance, placement assistance, alumni. Independent revenue/expense/student reports per academy.
6. **Recruitment** (domestic and abroad): candidates, resumes, skills, experience, qualifications, location preference, job category, employers, vacancies, requirements, candidate–vacancy matching (scored), shortlisting, interviews, feedback, offers, joining, placements, follow-ups. Abroad: documents, eligibility, visa process and decision, travel. Registration fees recorded separately, with a configurable legal/compliance note.
7. **IT Project Management**: extend the existing projects app with quotations, contracts, advance payments, milestones, deadlines, QA/testing status, bugs/issues, client approval, deliverables, maintenance, support tickets (with SLA), and profitability (revenue − time cost − expenses).
8. **HR**: extend people/attendance/leave with employee IDs, designation, team, employment status, shifts, holiday calendar, performance reviews, salary structures, payroll periods and records, payable/paid/pending, documents, resignation, exit clearance checklist. Payroll and sensitive HR data behind field-level permissions.
9. **Finance & Accounts**: proper double-entry ledger (`chart_of_accounts`, `journal_entries`, `journal_entry_lines` that must balance), income, expenses, invoices, supplier bills, receivables, payables, receipts, payment vouchers, payment allocations, refunds, petty cash, bank and cash accounts, budgets, financial approvals, P&L, cash flow, collection reports. Every transaction tagged with department, business unit and source record. **Posted entries are immutable**: corrections only via reversal or adjustment entries. Full audit trail. GST-ready (see Part C).
10. **Central Sales & Marketing**: central lead generation and distribution (round-robin, load-based, rule-based), campaigns, campaign source/UTM tracking, sales targets, team activity, department allocation, conversion, cost per lead and CAC. Central Sales supports divisions without taking ownership unless authorised.
11. **Reports & Analytics**: every report listed in SRS Module 11, filterable by date, department, business unit, team and employee; large reports generated in the background (Celery) with a download when ready; CSV/XLSX/PDF export subject to export permission.
12. **Notifications & Automation**: all 12 triggers in SRS Module 12 as seeded, editable rules (trigger → conditions → actions: notify, create task, escalate, change field, send message). Channels: in-app, email, push, WhatsApp/SMS where integrated. Per-user notification preferences. Escalation timers run in Celery beat.

### B3. Data model (SRS §6)
- Create the tables in SRS §6.2 (names may be Django-idiomatic, but each listed entity must exist) and the relationships in §6.3.
- Follow every rule in §6.4: unique IDs (UUID or bigint + human-readable code), `organisation_id` on org-owned data, `department_id`/`business_unit_id` where relevant, `created_by/updated_by/created_at/updated_at`, UTC storage with local display (default `Asia/Kolkata`), `TextChoices`/lookup tables for statuses, FK constraints, soft delete only where appropriate, protected file storage, no plaintext secrets.
- Put shared fields in abstract base models and scoping in a shared queryset manager so new modules inherit permissions automatically.

### B4. Screens & dashboards (SRS §7)
- Navigation: Dashboard, Leads, Sales Pipeline, Contacts, Customers, Follow-ups, Tasks, Academy, Recruitment, Projects, HR, Finance, Central Sales, Reports, Notifications, Settings. Show items only when permitted.
- Dashboards: CEO (§7.2), COO (§7.3), Department Head (§7.4), Employee (§7.5), each with every metric listed, scoped to the viewer's access. Directors see only explicitly authorised widgets.

### B5. KPIs & targets (SRS §8)
- Monthly and quarterly targets per department, business unit, team and employee.
- Seed the KPI lists for all 8 divisions and the 5 formulas in SRS §8.
- Custom KPI builder (metric source + filter + aggregation + formula).
- Consolidated company reports must de-duplicate leads that touch more than one division.
- A 30-day baseline flag so targets can be reviewed after initial data collection.

### B6. Approvals (SRS §9)
- Generic approval engine for: expense, discount, refund, leave, salary, purchase, quotation, contract, lead reassignment, financial adjustment (and migrate timesheet approval onto it).
- Multi-level chains with amount thresholds aligned to a delegation-of-authority matrix that management configures.
- Store requester, approver(s), request date, amount, decision, decision date, comments, attachments. Delegation while an approver is on leave.

### B7. Security (SRS §10)
HTTPS, Argon2 password hashing, MFA (TOTP) mandatory for privileged roles, record- and field-level access, session expiry, login history, failed-login monitoring and lockout, audit trail, signed/expiring file URLs, encrypted backups, API auth and rate limiting, input validation, OWASP Top 10 protections, secure mobile token storage, device/session revocation, privacy notice, retention policy, consent management, data access/deletion request workflow.

### B8. Integrations (SRS §11)
Build an **integration framework** first (provider interface, credentials stored encrypted in `integration_settings`, webhook receiver with signature verification, retry queue, per-integration logs), then adapters in this order, each behind a feature flag because costs need confirming: website enquiry forms (public lead-capture endpoint + embeddable form), Meta Lead Ads, email (SMTP/SES + inbound), WhatsApp Business Cloud API, SMS gateway, payment gateway (Razorpay), Google Calendar/Workspace, Microsoft 365, telephony/click-to-call, cloud file storage, accounting/GST export.

### B9. Non-functional (SRS §12)
Screens < 2–3 s, indexed search and filters, background report generation, 99.5% availability target, monitoring and alerts, automated backups with tested restore, DR plan, documented API (OpenAPI), automated tests, dev/staging/prod environments, deployment docs. New departments/business units/teams must be addable through the UI with no code change.

### B10. Mobile (SRS §3.2–3.3)
A cross-platform app (**Expo / React Native + TypeScript**, sharing API types with the web) using the same backend: secure login, employee dashboard, lead create/assign, call and meeting logging, follow-up reminders, tasks, attendance check-in/out (optional geo-tag), leave requests, student/candidate records per permission, payment status updates, push notifications, daily activity report, management dashboards per access level. Offline queue for supported actions with idempotency keys and conflict handling when connectivity returns.

### B11. Ownership (SRS §15)
All infra as code, documented in the repo; no dependency on any personal account; `.env.example` lists every secret; `docs/` contains architecture, data model, permission matrix, runbooks, third-party licence list and handover guide.

## PART C — ESSENTIAL THINGS THE SRS DOES NOT MENTION (build these too)

**Platform**
- Redis + Celery workers and beat (SLA timers, escalations, reports, imports, notifications).
- `drf-spectacular` OpenAPI schema and generated TypeScript client/types for web and mobile.
- Object storage via `django-storages` (S3-compatible / MinIO locally), virus scanning on upload, file size/type limits.
- Global search (Ctrl+K, already have `cmdk`) across leads, contacts, students, candidates, projects, invoices, scoped by permission (Postgres full-text + trigram).
- Saved views and filters, column chooser, bulk actions (assign, status, tag, export, delete) with permission checks.
- Custom fields per module and per department (admin-defined, typed, validated, reportable).
- Tags, @mentions and comments on every main record; activity timeline on every record.
- Import/export jobs with progress, error report download and rollback for imports.
- Feature flags so stages can be rolled out per department.
- Idempotency keys on payment and mobile-sync endpoints; optimistic concurrency (`version`/`updated_at` check) to stop silent overwrites.
- Health checks, structured logging, Sentry error tracking, uptime and queue monitoring.

**India-specific finance & compliance**
- GST: GSTIN on organisation/customers/vendors, HSN/SAC codes, CGST/SGST/IGST split by place of supply, tax invoice/credit note/debit note formats, GSTR-1/3B export, e-invoicing (IRN/QR) and e-way bill ready.
- TDS on vendor payments; PF, ESI, Professional Tax and TDS on salary in payroll; payslips (PDF) and Form 16 data.
- INR formatting (lakh/crore), Indian financial year (Apr–Mar), number series per financial year for invoices/receipts.
- Financial period close/lock.
- **DPDP Act 2023** compliance: consent records with purpose and timestamp, data-principal rights requests, retention schedules with automated purge/anonymisation, breach log.

**Business features that make the SRS usable**
- Lead capture web forms and landing-page snippets; UTM capture; lead scoring (rules-based).
- Email/WhatsApp/SMS template library with variables and approval status.
- Quotation → invoice → receipt chain with PDF generation and branded templates per division.
- Online payment links (Razorpay) on invoices and student fee instalments, with auto-reconciliation via webhook.
- Automated fee/payment reminders and dunning.
- Client / student / candidate **self-service portal** (view invoices and pay, download certificates, upload documents, see application status) behind separate auth.
- Document checklist per pipeline (Study Abroad, Abroad Jobs) with expiry tracking for passports/visas.
- Commission calculation for sales staff (`sales_commissions`) and referral/partner tracking.
- Holiday calendar, working-hours calendar per department (used by SLAs).
- Calendar view of meetings, interviews, batches and follow-ups with Google/Microsoft sync.
- Org chart view.
- Data migration tooling from current spreadsheets (mapping templates, dry run, reconcile report).
- In-app onboarding/help and a sandbox/demo seed covering every division and role (extend `seed_demo`).
- Multi-language-ready UI strings (English first).
- Accessibility (WCAG 2.1 AA) and responsive layouts for phone, tablet, laptop.

## PART D — HOW TO WORK

**Conventions you must follow**
- Backend: one Django app per domain (`orgs`, `rbac`, `crm` (leads, contacts, accounts, pipelines, activities), `sales`, `academy`, `recruitment`, `projects` (extend), `hr` (extend attendance/accounts), `finance`, `marketing`, `kpi`, `approvals`, `automation`, `integrations`, `reports`, `core`). Business rules live in `services.py`/`workflow.py`, not in views or serializers.
- Frontend: routes in `frontend/src/app/(app)/…`, domain UI in `frontend/src/features/<domain>`, shared primitives in `frontend/src/components/ui`. Read `frontend/AGENTS.md` and the Next.js docs in `node_modules/next/dist/docs/` before writing Next.js code: this version has breaking changes.
- **UI**: match the existing Notion design language exactly (Notion palette `#37352f` text, `#f7f7f5` sidebar, `#2383e2` blue, Notion tag colours, system font stack, 14px UI, 40px page titles, 30px sidebar rows, small radii, subtle shadows, minimal animation, Phosphor duotone icons). Use Notion patterns: database views with tabs (table / board / calendar / list), side peek for record detail, callouts, breadcrumbs. No gradients, glows or generic "AI" styling.
- Every endpoint: permission-scoped queryset, object permission, field-level filtering, pagination, filters, audit log entry on writes.
- Every module ships with: migrations, seed data in `seed_demo`, API tests (happy path + permission denial + scoping leak tests), and typecheck/lint/build passing.
- Never break existing features; when replacing something (roles, approvals, clients), write a data migration and keep tests green.
- Update `README.md` and `docs/` (data model, permission matrix, workflows) at the end of each stage.

**Stages (stop after each one, report, and wait for "continue")**

| Stage | Scope | Done when |
|---|---|---|
| 0 | Foundations: Redis/Celery, OpenAPI, object storage, base models, org → department → business unit → team, configurable RBAC + record/field scoping + sharing, migrate existing roles, MFA, login history, audit log upgrade, custom fields, global search, feature flags | Existing app works on the new RBAC; permission leak tests pass |
| 1 | Core CRM + Central Sales + FyndAds Agency + FyndAds Academy: leads, imports, duplicates, pipelines (all 8 seeded), follow-ups/SLA, contacts/accounts, campaigns, distribution, academy module, automation engine, approval engine, Employee + Dept Head dashboards | SRS acceptance criteria 1–9 pass for these divisions |
| 2 | Fynd Tech + Fynd Tech Academy + IT projects upgrade (quotations, contracts, milestones, bugs, deliverables, support tickets, profitability) | Criteria 5, 11 pass |
| 3 | Job Consultancy, Abroad Jobs, Study Abroad, India Education: recruitment module, document checklists, visa tracking, matching | Criterion 10 passes |
| 4 | HR + payroll + Finance (double-entry, GST, invoices, receipts, budgets, P&L, cash flow), portals, payment links, CEO/COO dashboards, KPI engine, full reports | Criteria 12, 13, 17 pass; trial balance always balances |
| 5 | Integrations framework + adapters, mobile app with offline sync, push notifications | Criterion 15 passes |
| 6 | Hardening: security review, DPDP workflows, performance (load test), backups + restore drill, monitoring, staging/prod deploy docs, data migration tooling, UAT checklist | Criteria 14, 16, 18 pass; all 18 criteria verified |

**At the end of each stage report:** what was built, the SRS sections it satisfies, migrations added, tests added and their results, anything deferred or assumed, and a short manual test script for the user. Before starting, produce a requirements-traceability matrix (`docs/traceability.md`) mapping every SRS line item and every Part C item to a stage, model, endpoint and screen, and keep it updated as items are completed.

**When something is ambiguous** (tax rules, fee legality, approval thresholds, KPI targets), implement it as configurable with a sensible default, record the assumption in `docs/assumptions.md`, and list it in the stage report rather than blocking.

Start with Stage 0 now: read the codebase and SRS, write `docs/traceability.md` and a short architecture plan, then implement Stage 0.
