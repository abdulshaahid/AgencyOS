"""Make the ledger tamper-proof at the database level (SRS 5.9.9, 6.4.8).

* A posted journal entry can't be updated or deleted, and its lines can't be inserted, changed or removed.
* An entry can only become POSTED if its lines balance (debits = credits > 0), and it can't be created as POSTED.

The demo reset and test teardown bypass this with ``SET LOCAL fb360.allow_audit_purge = 'on'`` (the same switch
as the audit log, ``apps.core.audit.allow_purge``).
"""

from django.db import migrations

from apps.core.db import RunSQLByVendor

FORWARD = """
CREATE OR REPLACE FUNCTION fb360_ledger_purge_allowed() RETURNS boolean AS $$
BEGIN
    RETURN coalesce(current_setting('fb360.allow_audit_purge', true), '') = 'on';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fb360_journal_entry_guard() RETURNS trigger AS $$
DECLARE
    dr numeric; cr numeric;
BEGIN
    IF fb360_ledger_purge_allowed() THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status = 'POSTED' THEN
            RAISE EXCEPTION 'A journal entry must be created as a draft and then posted'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;
    IF OLD.status = 'POSTED' THEN
        RAISE EXCEPTION 'Journal entry % is posted and can''t be changed (% blocked); reverse it instead',
            OLD.number, TG_OP USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    IF NEW.status = 'POSTED' THEN
        SELECT coalesce(sum(debit), 0), coalesce(sum(credit), 0) INTO dr, cr
            FROM finance_journalline WHERE entry_id = NEW.id;
        IF dr <> cr OR dr <= 0 THEN
            RAISE EXCEPTION 'Journal entry % does not balance (debits %, credits %)', NEW.number, dr, cr
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION fb360_journal_line_guard() RETURNS trigger AS $$
DECLARE
    st text;
BEGIN
    IF fb360_ledger_purge_allowed() THEN
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    IF TG_OP = 'INSERT' THEN
        SELECT status INTO st FROM finance_journalentry WHERE id = NEW.entry_id;
    ELSE
        SELECT status INTO st FROM finance_journalentry WHERE id = OLD.entry_id;
    END IF;
    IF st = 'POSTED' THEN
        RAISE EXCEPTION 'Lines of a posted journal entry can''t be changed (% blocked)', TG_OP
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.entry_id <> OLD.entry_id THEN
        SELECT status INTO st FROM finance_journalentry WHERE id = NEW.entry_id;
        IF st = 'POSTED' THEN
            RAISE EXCEPTION 'Lines can''t be moved into a posted entry' USING ERRCODE = 'insufficient_privilege';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS finance_journalentry_guard ON finance_journalentry;
CREATE TRIGGER finance_journalentry_guard
    BEFORE INSERT OR UPDATE OR DELETE ON finance_journalentry
    FOR EACH ROW EXECUTE FUNCTION fb360_journal_entry_guard();

DROP TRIGGER IF EXISTS finance_journalline_guard ON finance_journalline;
CREATE TRIGGER finance_journalline_guard
    BEFORE INSERT OR UPDATE OR DELETE ON finance_journalline
    FOR EACH ROW EXECUTE FUNCTION fb360_journal_line_guard();
"""

BACKWARD = """
DROP TRIGGER IF EXISTS finance_journalentry_guard ON finance_journalentry;
DROP TRIGGER IF EXISTS finance_journalline_guard ON finance_journalline;
DROP FUNCTION IF EXISTS fb360_journal_entry_guard();
DROP FUNCTION IF EXISTS fb360_journal_line_guard();
DROP FUNCTION IF EXISTS fb360_ledger_purge_allowed();
"""


# SQLite (single-server hosting): the same rules as triggers. fb360_purge_allowed() comes from config.db.sqlite.
# Amounts are compared rounded to the paise, since SQLite sums decimals as floating point.
_PURGE_OFF = "fb360_purge_allowed() = 0"
_POSTED = "(SELECT status FROM finance_journalentry WHERE id = {}) = 'POSTED'"
_DR = "round(coalesce((SELECT sum(debit) FROM finance_journalline WHERE entry_id = NEW.id), 0), 2)"
_CR = "round(coalesce((SELECT sum(credit) FROM finance_journalline WHERE entry_id = NEW.id), 0), 2)"


def _trigger(name, when, table, condition, message):
    return (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {when} ON {table} WHEN {_PURGE_OFF} AND ({condition}) "
            f"BEGIN SELECT RAISE(ABORT, '{message}'); END")


SQLITE_FORWARD = [
    _trigger("finance_journalentry_no_posted_insert", "INSERT", "finance_journalentry", "NEW.status = 'POSTED'",
             "A journal entry must be created as a draft and then posted"),
    _trigger("finance_journalentry_posted_update", "UPDATE", "finance_journalentry", "OLD.status = 'POSTED'",
             "A posted journal entry can''t be changed (UPDATE blocked); reverse it instead"),
    _trigger("finance_journalentry_posted_delete", "DELETE", "finance_journalentry", "OLD.status = 'POSTED'",
             "A posted journal entry can''t be changed (DELETE blocked); reverse it instead"),
    _trigger("finance_journalentry_balance", "UPDATE", "finance_journalentry",
             f"NEW.status = 'POSTED' AND ({_DR} <> {_CR} OR {_DR} <= 0)", "Journal entry does not balance"),
    _trigger("finance_journalline_posted_insert", "INSERT", "finance_journalline", _POSTED.format("NEW.entry_id"),
             "Lines of a posted journal entry can''t be changed (INSERT blocked)"),
    _trigger("finance_journalline_posted_update", "UPDATE", "finance_journalline",
             f"{_POSTED.format('OLD.entry_id')} OR {_POSTED.format('NEW.entry_id')}",
             "Lines of a posted journal entry can''t be changed (UPDATE blocked)"),
    _trigger("finance_journalline_posted_delete", "DELETE", "finance_journalline", _POSTED.format("OLD.entry_id"),
             "Lines of a posted journal entry can''t be changed (DELETE blocked)"),
]
SQLITE_BACKWARD = [f"DROP TRIGGER IF EXISTS {name}" for name in (
    "finance_journalentry_no_posted_insert", "finance_journalentry_posted_update",
    "finance_journalentry_posted_delete", "finance_journalentry_balance", "finance_journalline_posted_insert",
    "finance_journalline_posted_update", "finance_journalline_posted_delete")]


class Migration(migrations.Migration):
    dependencies = [("finance", "0001_initial")]
    operations = [RunSQLByVendor(postgresql=(FORWARD, BACKWARD), sqlite=(SQLITE_FORWARD, SQLITE_BACKWARD))]
