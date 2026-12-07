# Agency OS

Internal operations workspace for an agency: people, departments, clients, projects and tasks, time tracking with weekly timesheets, attendance, leave, approvals and reports. The UI follows Notion's look and feel.

| Layer | Stack |
|---|---|
| Backend | Python 3.12, Django 6, Django REST Framework, PostgreSQL 16 |
| Frontend | Next.js 16 (App Router), React 19, Tailwind CSS 4, TanStack Query, Radix UI, dnd-kit |
| Auth | Django session cookie + CSRF. Next.js proxies `/api/*` to Django, so the browser only ever talks to one origin. |

```
backend/    Django project (config/) and apps: accounts, clients, projects, timesheets, attendance, core
frontend/   Next.js app (src/app routes, src/features domain UI, src/components/ui primitives)
docker-compose.yml   Postgres + API + UI in one command
```

## Running locally

**1. Database.** Start any PostgreSQL 16. For example:

```bash
docker run -d --name agencyos-db -p 5435:5432 \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=agencyos_django postgres:16-alpine
```

**2. Backend** (port 8000):

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then edit DATABASE_URL / secret if needed
python manage.py migrate
python manage.py seed_demo      # optional demo data (--reset to wipe and re-seed)
python manage.py runserver 127.0.0.1:8000
```

**3. Frontend** (port 3005):

```bash
cd frontend
pnpm install
cp .env.example .env.local      # BACKEND_URL=http://127.0.0.1:8000
pnpm dev
```

Open http://localhost:3005. If you serve the UI on another origin or port, add it to `CSRF_TRUSTED_ORIGINS` in `backend/.env` and restart Django.

### With Docker

```bash
DJANGO_SECRET_KEY=$(openssl rand -hex 32) docker compose up --build
docker compose exec backend python manage.py seed_demo
```

## Demo accounts

All accounts use the password `Agency@2026`. The login page shows one-click demo buttons only when `NEXT_PUBLIC_SHOW_DEMO_ACCOUNTS=true`.

| Role | Email |
|---|---|
| Admin | admin@agencyos.dev |
| HR | hr@agencyos.dev, farah@agencyos.dev |
| Manager | arjun@ (Engineering), sara@ (Marketing), rohan@ (Design), leela@ (Client Services) agencyos.dev |
| Employee | rahul@, neha@, kiran@, aditya@, sneha@, zoya@, ananya@, isha@, tara@, vikram@, meera@, dev@, nikhil@, omkar@, riya@agencyos.dev |

The seed covers six weeks of attendance, time entries and timesheets, plus leave history, task reviews,
comments, notifications and an audit trail, so every role has a populated workspace. `rahul@` has a task in
every workflow state (overdue, due today, in review, changes requested) and a returned timesheet.
`karan@agencyos.dev` is a deactivated account.

## Roles and access

The capability matrix is defined once in `backend/apps/core/capabilities.py`. It is sent to the UI through `/api/auth/me` and enforced again by every API view.

| Capability | Admin | HR | Manager | Employee |
|---|:-:|:-:|:-:|:-:|
| Manage people and departments | ✓ | ✓ | | |
| View and manage clients | ✓ | | ✓ (own accounts) | |
| View projects | ✓ (all) | | ✓ (managed and member) | ✓ (member) |
| Create projects | ✓ | | ✓ | |
| Log time | ✓ | | ✓ | ✓ |
| Approve timesheets | ✓ | | ✓ (direct and indirect reports) | |
| Approve leave | ✓ | ✓ | ✓ (team) | |
| Team attendance | ✓ | ✓ | ✓ (team) | |
| Edit attendance (with a required note) | ✓ | ✓ | | |
| Reports and CSV export | ✓ | ✓ | ✓ (team scope) | |
| Audit log | ✓ | | | |

Other rules:
- HR cannot create or edit admins.
- Nobody can change their own role or deactivate themselves.
- Reporting lines cannot be circular.
- Hourly cost is visible only to the person themselves, HR and admins.

## Workflows

**Tasks**: `Backlog → To do → In progress → In review → Done`, plus `Changes requested`.
- Assignees can move their own tasks forward as far as *In review*.
- Only the project manager or an admin can mark a task *Done* or request changes. A change request needs a note.
- Every transition is written to the activity log and notifies the people involved.
- Assignees can edit only the description, dates, labels and estimate of their tasks.

**Timesheets**: weeks start on Monday and move `Draft → Submitted → Approved / Rejected`.
- Submitted and approved weeks are locked.
- A submission can be recalled until it is reviewed.
- Time entries are validated: you must be a project member, the project must not be closed, dates can't be in the future, and the daily total is capped at 16 hours.

**Attendance and leave**: one check-in/out per day.
- A check-in after 09:30 is marked *late*; a day under 4 hours worked is a *half day*.
- Leave requests are checked against balances (Annual 18, Sick 10, Casual 8, Unpaid) and against overlapping requests.
- Leave is approved by the employee's manager, HR or an admin.

## Tests and checks

```bash
cd backend && python manage.py test               # API, permissions and workflow tests
cd frontend && pnpm typecheck && pnpm lint && pnpm build
```

## Production notes

- Set `DJANGO_DEBUG=false`, a long random `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.
- Serve over HTTPS. When not in debug mode, cookies are `Secure` by default.
- The backend image runs migrations, then starts gunicorn; whitenoise serves static files.
- The frontend builds as a standalone Next.js server. `BACKEND_URL` is read **at build time**, because rewrites are compiled into the build.
