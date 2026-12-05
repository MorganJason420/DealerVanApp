from django.db import migrations


def protect_audit(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    table = 'audit_auditevent'
    schema_editor.execute(f'REVOKE UPDATE, DELETE, TRUNCATE ON TABLE {table} FROM PUBLIC')
    schema_editor.execute("CREATE OR REPLACE FUNCTION prevent_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Audit events are immutable'; END $$")
    schema_editor.execute(f'CREATE TRIGGER audit_event_no_update BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation()')


class Migration(migrations.Migration):
    dependencies=[('audit','0001_initial')]
    operations=[migrations.RunPython(protect_audit,migrations.RunPython.noop)]
