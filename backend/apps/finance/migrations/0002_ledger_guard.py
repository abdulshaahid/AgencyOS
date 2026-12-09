"""Make the ledger tamper-proof at the database level (SRS 5.9.9, 6.4.8).

* A posted journal entry can't be updated or deleted, and its lines can't be inserted, changed or removed.
* An entry can only become POSTED if its lines balance (debits = credits > 0), and it can't be created as POSTED.

The demo reset and test teardown bypass this with ``SET LOCAL fb360.allow_audit_purge = 'on'`` (the same switch
as the audit log, ``apps.core.audit.allow_purge``).
"""

from django.db import migrations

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


class Migration(migrations.Migration):
    dependencies = [("finance", "0001_initial")]
    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
