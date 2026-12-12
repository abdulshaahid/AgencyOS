# Hosting on PythonAnywhere (free plan)

FyndBiz 360 runs on one free PythonAnywhere web app at `https://<username>.pythonanywhere.com`. The Django
backend and the Next.js frontend share the app.

The free plan has no Node, Postgres, Redis or background tasks, so this setup works differently from the
Docker deployment in [`DEPLOYMENT.md`](DEPLOYMENT.md):

| Part | Docker deployment | PythonAnywhere (free) |
|---|---|---|
| Frontend | Next.js server | Static export, served by Django (WhiteNoise and `apps/core/frontend.py`) |
| Database | PostgreSQL 16 | SQLite in `~/fyndbiz-data/db.sqlite3` |
| Background jobs | Celery worker and beat | Run inline during requests (`INLINE_SCHEDULER`, `CELERY_TASK_ALWAYS_EAGER`) |
| Cache | Redis | Files in `~/fyndbiz-data/cache` |
| Frontend build | Docker image | GitHub Actions, pushed to the `pythonanywhere-frontend` branch |

## One-time setup

### 1. Build the frontend (GitHub)

PythonAnywhere can't run Node, so GitHub Actions builds the frontend.

1. Push `main`. The **Release** workflow builds the frontend and force-pushes it to the
   `pythonanywhere-frontend` branch.
2. To build without a release, open **Actions → PythonAnywhere frontend → Run workflow**.
3. Optional: set the repository variable `PA_SHOW_DEMO_ACCOUNTS=true` to show the one-click demo logins on
   the sign-in page. Only do this for a demo site.

### 2. Create the web app (PythonAnywhere)

**Web** tab → **Add a new web app** → **Manual configuration** (not "Django") → **Python 3.13** (or 3.12).

### 3. Run the setup script

Open a **Bash console** (Consoles tab) and paste:

```bash
git clone https://github.com/abdulshaahid/AgencyOS.git ~/fyndbiz
bash ~/fyndbiz/deploy/pythonanywhere/setup.sh --demo
```

- `--demo` loads the demo company and accounts (password `Agency@2026`) and turns off MFA for them.
- Leave it out for a real company. The script will then ask you to create the first admin.

The script:

- fetches the frontend build;
- creates the virtualenv `~/.virtualenvs/fyndbiz`;
- writes `backend/.env` with new secrets;
- migrates the database and collects static files;
- replaces the WSGI file (the original is kept as `.orig`).

It is safe to run again: it keeps the existing `.env`, database and uploads.

> **Keep a copy of `~/fyndbiz/backend/.env`** (in a password manager, for example).
> `FIELD_ENCRYPTION_KEY` decrypts stored bank and identity numbers. If you lose it, that data is gone.

### 4. Finish on the Web tab

The script prints these steps at the end:

1. **Virtualenv**: `/home/<username>/.virtualenvs/fyndbiz`
2. **Python version**: the one the script used.
3. **Security → Force HTTPS**: on.
4. **Reload**, then open `https://<username>.pythonanywhere.com`.

Optional, for faster loading: under **Static files** add:

| URL | Directory |
|---|---|
| `/_next/static/` | `/home/<username>/fyndbiz-frontend/_next/static/` |
| `/static/` | `/home/<username>/fyndbiz/backend/staticfiles/` |

## Updating

1. Push to `main` and wait for the Release workflow to finish. It rebuilds the frontend.
2. In a Bash console on PythonAnywhere, run:

```bash
bash ~/fyndbiz/deploy/pythonanywhere/update.sh
```

This pulls the code and frontend, installs dependencies, backs up the database, migrates and reloads the site.

## Backups and restore

- `setup.sh` and `update.sh` copy the database into `~/fyndbiz-data/backups/` before migrating. The last 7
  copies are kept.
- Uploads are stored in `~/fyndbiz-data/media/`.
- To keep an off-site copy, use the **Files** tab to download the database and the `media` folder.

To restore a backup:

```bash
cp ~/fyndbiz-data/backups/db-YYYYMMDD-HHMMSS-pre-update.sqlite3 ~/fyndbiz-data/db.sqlite3
touch /var/www/<username>_pythonanywhere_com_wsgi.py   # reloads the site
```

## Limitations of the free plan

- **The web app sleeps after about 3 months.** PythonAnywhere emails you first. Press "Run until 3 months from
  today" on the Web tab to keep it running.
- **Disk is 512 MB.** A fresh install uses about 190 MB. Uploads count against the limit.
- **SQLite allows one writer at a time.** That is fine for a small team, but use Postgres (a paid plan or the
  Docker deployment) for heavy use. Also on SQLite:
  - Search matches substrings only (no fuzzy matching).
  - A few "unique unless empty" rules (`nulls_distinct`) are not enforced by the database.
  - Tamper protection for the audit log and posted ledger entries works through SQLite triggers.
- **Scheduled jobs run only while people use the site.** Examples are reminders, expiring access and data
  pruning. They run at most once a minute, during an API request, so a job can be late after a quiet night.
- **Outbound internet is limited to an allowlist.** Calls to services that aren't on it (some payment gateways,
  WhatsApp and SMS providers) fail. The free plan also can't send email through outside SMTP servers.
  Emails are printed to the server log (Web tab → Log files) instead.
- **CPU:** consoles and scripts get 100 CPU-seconds a day. Running `update.sh` uses some of that; the web app
  itself does not.

## Troubleshooting

- **Error page or "Something went wrong"**: check **Web tab → Log files → Error log**.
- **Blank page or 404 on every page**: the frontend wasn't fetched. Check that the `pythonanywhere-frontend`
  branch exists on GitHub, then run `update.sh`.
- **"DisallowedHost" or CSRF errors**: `DJANGO_ALLOWED_HOSTS`, `APP_URL` and `CSRF_TRUSTED_ORIGINS` in
  `~/fyndbiz/backend/.env` must match the site's address. Reload the site after changing them.
- **"Python 3.12 or newer is needed"**: **Account → System image**, choose the newest image, then run
  `setup.sh` again.
