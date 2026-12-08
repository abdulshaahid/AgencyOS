"""Seed the standard document types (passport, PCC, transcripts, …). Checklists are added per department from
Settings → Document checklists, or by the demo seed."""

from django.db import migrations


def forwards(apps, schema_editor):
    from apps.documents.defaults import ensure_document_types

    ensure_document_types(apps.get_model("documents", "DocumentType"))


class Migration(migrations.Migration):
    dependencies = [("documents", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
