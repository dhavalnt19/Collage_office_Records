from typing import ClassVar

from django.db import migrations


def install(apps, schema_editor):
    apps.get_model("records", "Policy").objects.filter(college="College Office").update(
        college="Collage Office Records"
    )
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("""CREATE FUNCTION records_reject_history_edit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Activity history is append-only'; END; $$""")
        schema_editor.execute("""CREATE TRIGGER records_history_lock BEFORE DELETE OR UPDATE OR TRUNCATE ON records_event
            FOR EACH STATEMENT EXECUTE FUNCTION records_reject_history_edit()""")
    elif schema_editor.connection.vendor == "sqlite":
        for action in ["UPDATE", "DELETE"]:
            schema_editor.execute(f"""CREATE TRIGGER lock_history_{action} BEFORE {action} ON records_event
              BEGIN SELECT RAISE(ABORT,'Activity history is append-only'); END""")


class Migration(migrations.Migration):
    dependencies: ClassVar = [("records", "0004_registration_and_audit")]
    operations: ClassVar = [migrations.RunPython(install)]
