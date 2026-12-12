"""Make the audit log append-only at the database level.

UPDATE and DELETE raise unless the current transaction ran ``SET LOCAL fb360.allow_audit_purge = 'on'``
(see ``apps.core.audit.allow_purge``) — used only by the demo reset and, later, the retention purge.
"""

from django.db import migrations

from apps.core.db import RunSQLByVendor

FORWARD = """
CREATE OR REPLACE FUNCTION fb360_audit_guard() RETURNS trigger AS $$
BEGIN
    IF coalesce(current_setting('fb360.allow_audit_purge', true), '') = 'on' THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'core_activitylog is append-only (% blocked)', TG_OP USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS core_activitylog_immutable ON core_activitylog;
CREATE TRIGGER core_activitylog_immutable
    BEFORE UPDATE OR DELETE ON core_activitylog
    FOR EACH ROW EXECUTE FUNCTION fb360_audit_guard();

DROP TRIGGER IF EXISTS core_activitylog_no_truncate ON core_activitylog;
CREATE TRIGGER core_activitylog_no_truncate
    BEFORE TRUNCATE ON core_activitylog
    FOR EACH STATEMENT EXECUTE FUNCTION fb360_audit_guard();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS core_activitylog_immutable ON core_activitylog;
DROP TRIGGER IF EXISTS core_activitylog_no_truncate ON core_activitylog;
DROP FUNCTION IF EXISTS fb360_audit_guard();
"""


# SQLite (single-server hosting): the same guard as triggers; fb360_purge_allowed() is provided by
# config.db.sqlite and reflects apps.core.audit.allow_purge(). SQLite has no TRUNCATE.
SQLITE_FORWARD = [
    """CREATE TRIGGER IF NOT EXISTS core_activitylog_no_update BEFORE UPDATE ON core_activitylog
       WHEN fb360_purge_allowed() = 0
       BEGIN SELECT RAISE(ABORT, 'core_activitylog is append-only (UPDATE blocked)'); END""",
    """CREATE TRIGGER IF NOT EXISTS core_activitylog_no_delete BEFORE DELETE ON core_activitylog
       WHEN fb360_purge_allowed() = 0
       BEGIN SELECT RAISE(ABORT, 'core_activitylog is append-only (DELETE blocked)'); END""",
]
SQLITE_BACKWARD = [
    "DROP TRIGGER IF EXISTS core_activitylog_no_update",
    "DROP TRIGGER IF EXISTS core_activitylog_no_delete",
]


class Migration(migrations.Migration):
    dependencies = [("core", "0002_platform_foundations")]

    operations = [RunSQLByVendor(postgresql=(FORWARD, BACKWARD), sqlite=(SQLITE_FORWARD, SQLITE_BACKWARD))]
