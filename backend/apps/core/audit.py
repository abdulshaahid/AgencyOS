from contextlib import contextmanager

from django.db import connection, transaction


@contextmanager
def allow_purge():
    """Permit UPDATE/DELETE on the audit log inside this block (demo reset and retention purge only)."""
    with transaction.atomic():
        if connection.vendor == "sqlite":
            # config.db.sqlite exposes this flag to the triggers as fb360_purge_allowed().
            connection.fb360_allow_purge = True
            try:
                yield
            finally:
                connection.fb360_allow_purge = False
            return
        with connection.cursor() as cur:
            cur.execute("SET LOCAL fb360.allow_audit_purge = 'on'")
        try:
            yield
        finally:
            with connection.cursor() as cur:
                cur.execute("SET LOCAL fb360.allow_audit_purge = 'off'")
