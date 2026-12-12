# Shared by setup.sh and update.sh. Paths on the PythonAnywhere account (all under $HOME).
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"   # this repository
BACKEND="$APP/backend"
FRONT="$HOME/fyndbiz-frontend"                               # static frontend (branch pythonanywhere-frontend)
DATA="$HOME/fyndbiz-data"                                    # database, uploads, cache, backups
VENV="$HOME/.virtualenvs/fyndbiz"
FRONT_BRANCH="pythonanywhere-frontend"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# The web app's WSGI file, created by PythonAnywhere when the web app is added (Web tab).
find_wsgi() {
  local files=() f
  shopt -s nullglob
  # WSGI_DIR: only for testing these scripts away from PythonAnywhere.
  for f in "${WSGI_DIR:-/var/www}"/*_wsgi.py; do files+=("$f"); done
  shopt -u nullglob
  [ ${#files[@]} -gt 0 ] || fail "No web app yet. On the Web tab: Add a new web app → Manual configuration →
       Python 3.13 (or 3.12). Then run this script again."
  for f in "${files[@]}"; do
    case "$(basename "$f")" in "$(printf %s "$USER" | tr "[:upper:]" "[:lower:]")"_*) echo "$f"; return ;; esac
  done
  echo "${files[0]}"
}

# muhammedfasal1122_pythonanywhere_com_wsgi.py → muhammedfasal1122.pythonanywhere.com
domain_of() { basename "$1" _wsgi.py | tr '_' '.'; }

manage() { (cd "$BACKEND" && "$VENV/bin/python" manage.py "$@"); }

# Consistent copy of the SQLite database while the site is running (SQLite's online backup API).
backup_db() {
  local db="$DATA/db.sqlite3" out
  [ -f "$db" ] || return 0
  mkdir -p "$DATA/backups"
  out="$DATA/backups/db-$(date +%Y%m%d-%H%M%S)-$1.sqlite3"
  "$VENV/bin/python" - "$db" "$out" <<'PY'
import sqlite3, sys
src, dst = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
PY
  chmod 600 "$out"
  echo "Database backed up to $out"
  # Keep the newest 7 (disk is small on the free plan).
  ls -1t "$DATA"/backups/db-*.sqlite3 2>/dev/null | tail -n +8 | while IFS= read -r old; do rm -f "$old"; done
}

update_frontend() {
  local repo
  repo="$(git -C "$APP" remote get-url origin)"
  if [ -d "$FRONT/.git" ]; then
    git -C "$FRONT" fetch -q --depth 1 origin "$FRONT_BRANCH" \
      && git -C "$FRONT" reset -q --hard FETCH_HEAD
  else
    git clone -q --depth 1 --branch "$FRONT_BRANCH" "$repo" "$FRONT" 2>/dev/null \
      || fail "The branch '$FRONT_BRANCH' does not exist yet. On GitHub: Actions → PythonAnywhere frontend →
       Run workflow (it builds the frontend; it also runs after every push to main). Then run this again."
  fi
  echo "Frontend: $(head -1 "$FRONT/BUILD.txt" 2>/dev/null || echo 'unknown build')"
}

reload_site() {
  touch "$1"   # PythonAnywhere reloads the web app when its WSGI file changes
  echo "Reload requested. It takes a few seconds."
}
