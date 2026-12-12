"""Serve the statically exported Next.js app (``pnpm build:static`` → frontend/out) from Django.

Used on hosts that run only Python, such as PythonAnywhere, where no Node.js server is available. Enabled by
setting FRONTEND_DIR to the export folder; with a Node.js frontend (Docker, Vercel) this module is unused.

* Exact files (``/_next/static/…``, ``/icon.svg``, ``/projects.txt``) are served by WhiteNoise before Django's URL
  routing (settings: WHITENOISE_ROOT = FRONTEND_DIR); this view handles pages and everything WhiteNoise has no
  file for.
* Pages: ``/projects`` → ``projects.html``.
* Detail pages: the export contains one shell per dynamic route, built with the placeholder ``_``
  (frontend/src/lib/static-shell.ts). ``/projects/42`` → ``projects/_.html``, and the router payloads under it
  (``/projects/42.txt``, ``/projects/42/__next….txt``) map the same way. The page reads 42 from the URL.
* Signed-out visitors are sent to /login, as frontend/src/proxy.ts does for the Node.js server. Real
  authorisation still happens on every API call.
"""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_safe

PLACEHOLDER = "_"
# Pages anyone may open without signing in (mirrors frontend/src/proxy.ts).
PUBLIC_PREFIXES = ("login", "verify/", "pay/", "portal")


def _root() -> Path:
    return Path(settings.FRONTEND_DIR).resolve()


def _is_payload(path: str) -> bool:
    """Router data the Next.js client fetches while navigating (not a page someone opens)."""
    return path.endswith(".txt")


def _resolve(path: str) -> Path | None:
    """Map a request path (no leading slash) to a file in the export, substituting the placeholder for
    segments that have no file or folder of their own."""
    root = _root()
    segments = [s for s in path.split("/") if s]
    if any(s in (".", "..") or "\\" in s or "\x00" in s for s in segments):
        return None
    page = not _is_payload(path)
    current = root
    for i, seg in enumerate(segments):
        last = i == len(segments) - 1
        if not last:
            if (current / seg).is_dir():
                current = current / seg
            elif (current / PLACEHOLDER).is_dir() or (current / f"{PLACEHOLDER}.html").is_file():
                current = current / PLACEHOLDER
            else:
                return None
            continue
        names = [f"{seg}.html", f"{seg}/index.html"] if page else [seg]
        if page:
            names.append(f"{PLACEHOLDER}.html")
        elif seg.endswith(".txt"):
            names.append(f"{PLACEHOLDER}.txt")
        for name in names:
            candidate = current / name
            if candidate.is_file():
                current = candidate
                break
        else:
            return None
    if not segments:
        current = root / "index.html"
    current = current.resolve()
    if root not in current.parents or not current.is_file():
        return None
    return current


def _file(path: Path, status: int = 200) -> FileResponse:
    content_type = "text/html; charset=utf-8" if path.suffix == ".html" else (
        "text/plain; charset=utf-8" if path.suffix == ".txt" else mimetypes.guess_type(path.name)[0])
    response = FileResponse(path.open("rb"), content_type=content_type or "application/octet-stream", status=status)
    # Pages and router data change with every deploy; hashed assets under /_next/static are cached by WhiteNoise.
    response["Cache-Control"] = "no-cache"
    return response


@require_safe
def serve(request, path: str = ""):
    path = path.strip("/")
    signed_in = settings.SESSION_COOKIE_NAME in request.COOKIES
    if not path:
        return HttpResponseRedirect("/dashboard" if signed_in else "/login")
    if not _is_payload(path) and not signed_in and not path.startswith(PUBLIC_PREFIXES):
        target = request.get_full_path()
        login = "/login"
        if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
            from urllib.parse import quote

            login += f"?next={quote(target, safe='/')}"
        return HttpResponseRedirect(login)
    found = _resolve(path)
    if found is not None:
        return _file(found)
    not_found = _root() / "404.html"
    if not _is_payload(path) and not_found.is_file():
        return _file(not_found, status=404)
    raise Http404
