"""Database helpers that keep PostgreSQL-specific SQL working on the SQLite fallback backend."""

from django.db import migrations


class RunSQLByVendor(migrations.RunSQL):
    """RunSQL with one script per database vendor. A vendor without a script is skipped.

    ``RunSQLByVendor(postgresql=(forward, backward), sqlite=(forward, backward))``
    """

    def __init__(self, *, postgresql, sqlite=None, **kwargs):
        self.by_vendor = {"postgresql": postgresql, "sqlite": sqlite}
        super().__init__(postgresql[0], postgresql[1], **kwargs)

    def deconstruct(self):
        name, args, kwargs = super().deconstruct()
        kwargs.pop("sql", None)
        kwargs.pop("reverse_sql", None)
        return name, args, {**kwargs, "postgresql": self.by_vendor["postgresql"], "sqlite": self.by_vendor["sqlite"]}

    def _script(self, schema_editor, index):
        scripts = self.by_vendor.get(schema_editor.connection.vendor)
        return scripts[index] if scripts else None

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        sql = self._script(schema_editor, 0)
        if sql and self.allow_migrate_model_or_database(app_label, schema_editor):
            self._run_sql(schema_editor, sql)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        sql = self._script(schema_editor, 1)
        if sql and self.allow_migrate_model_or_database(app_label, schema_editor):
            self._run_sql(schema_editor, sql)

    def allow_migrate_model_or_database(self, app_label, schema_editor):
        from django.db import router

        return router.allow_migrate(schema_editor.connection.alias, app_label, **self.hints)
