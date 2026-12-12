"""Single-server hosting (PythonAnywhere): the inline scheduler and the static-export frontend view."""

import tempfile
from pathlib import Path

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from apps.core import frontend
from apps.core.inline_scheduler import run_due_jobs


class InlineSchedulerTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_interval_jobs_run_once_then_wait_and_clock_jobs_wait_for_their_time(self):
        first = run_due_jobs()
        self.assertIn("expire-access-grants", first)
        self.assertIn("run-scheduled-automations", first)
        self.assertNotIn("payment-reminders", first)  # crontab job: first sighting only records the time
        self.assertEqual(run_due_jobs(), [])

    def test_a_held_lock_means_another_worker_is_running_them(self):
        cache.add("fb360:inline-scheduler:lock", "1")
        self.assertEqual(run_due_jobs(), [])


class FrontendViewTests(SimpleTestCase):
    rf = RequestFactory()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        for f in ("login.html", "projects.html", "404.html", "projects/_.html", "projects/_.txt",
                  "projects/_/__next.page.txt", "verify/_.html"):
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(f)
        self.override = override_settings(FRONTEND_DIR=str(root))
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        self.dir.cleanup()

    def get(self, path, signed_in=True):
        req = self.rf.get(path)
        if signed_in:
            req.COOKIES["aos_session"] = "x"
        return frontend.serve(req, path.lstrip("/"))

    def body(self, resp):
        return b"".join(resp.streaming_content).decode()

    def test_pages_and_detail_shells(self):
        self.assertEqual(self.body(self.get("/projects")), "projects.html")
        self.assertEqual(self.body(self.get("/projects/42")), "projects/_.html")
        self.assertEqual(self.body(self.get("/projects/42.txt")), "projects/_.txt")
        self.assertEqual(self.body(self.get("/projects/42/__next.page.txt")), "projects/_/__next.page.txt")

    def test_signed_out_visitors_go_to_login_except_public_pages(self):
        resp = self.get("/projects/42?view=list", signed_in=False)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp["Location"], "/login?next=/projects/42%3Fview%3Dlist")
        self.assertEqual(self.get("/verify/ABC", signed_in=False).status_code, 200)
        self.assertEqual(self.get("/login", signed_in=False).status_code, 200)

    def test_unknown_paths_and_path_tricks_get_404(self):
        for path in ("/nope", "/projects/42/deeper/still", "/../settings.py", "/projects/../../etc/passwd"):
            resp = self.get(path)
            self.assertEqual(resp.status_code, 404, path)
