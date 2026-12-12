"""SQLite backend for single-server hosting without PostgreSQL (e.g. PythonAnywhere's free plan).

PostgreSQL stays the primary database. This backend only papers over what SQLite lacks:

* PostgreSQL-only indexes (``GinIndex`` with ``gin_trgm_ops``) are skipped. They only speed up fuzzy search,
  which falls back to substring matching on SQLite (``apps.core.search``).
* ``fb360_purge_allowed()`` is a SQL function the SQLite audit/ledger triggers call: it reports whether the
  current connection is inside ``apps.core.audit.allow_purge()``, the equivalent of PostgreSQL's
  ``SET LOCAL fb360.allow_audit_purge``.

Selected automatically in settings when DATABASE_URL starts with ``sqlite://``.
"""

from django.contrib.postgres.indexes import PostgresIndex
from django.db.backends.sqlite3 import base, schema


class DatabaseSchemaEditor(schema.DatabaseSchemaEditor):
    @staticmethod
    def _postgres_only(index) -> bool:
        return isinstance(index, PostgresIndex)

    def add_index(self, model, index):
        if not self._postgres_only(index):
            super().add_index(model, index)

    def remove_index(self, model, index):
        if not self._postgres_only(index):
            super().remove_index(model, index)

    def rename_index(self, model, old_index, new_index):
        if not self._postgres_only(new_index):
            super().rename_index(model, old_index, new_index)

    def _model_indexes_sql(self, model):
        indexes = model._meta.indexes
        if not any(self._postgres_only(i) for i in indexes):
            return super()._model_indexes_sql(model)
        # Temporarily hide the PostgreSQL-only indexes from the base implementation.
        model._meta.indexes = [i for i in indexes if not self._postgres_only(i)]
        try:
            return super()._model_indexes_sql(model)
        finally:
            model._meta.indexes = indexes


class DatabaseWrapper(base.DatabaseWrapper):
    SchemaEditorClass = DatabaseSchemaEditor

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fb360_allow_purge = False

    def get_new_connection(self, conn_params):
        conn = super().get_new_connection(conn_params)
        conn.create_function("fb360_purge_allowed", 0, lambda: 1 if self.fb360_allow_purge else 0)
        return conn
