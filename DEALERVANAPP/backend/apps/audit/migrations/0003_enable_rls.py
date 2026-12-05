from django.db import migrations


def enable_rls(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    table_sql = """
ALTER TABLE trips_trip ENABLE ROW LEVEL SECURITY;
ALTER TABLE trips_trip FORCE ROW LEVEL SECURITY;
ALTER TABLE notifications_notification ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications_notification FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS trips_actor_policy ON trips_trip;
CREATE POLICY trips_actor_policy ON trips_trip USING (
  current_setting('dealervan.actor_role', true) = 'ADMINISTRATOR'
  OR driver_id::text = current_setting('dealervan.actor_id', true)
) WITH CHECK (
  current_setting('dealervan.actor_role', true) = 'ADMINISTRATOR'
  OR driver_id::text = current_setting('dealervan.actor_id', true)
);
DROP POLICY IF EXISTS notifications_actor_policy ON notifications_notification;
CREATE POLICY notifications_actor_policy ON notifications_notification USING (
  recipient_id::text = current_setting('dealervan.actor_id', true)
  OR current_setting('dealervan.actor_role', true) = 'ADMINISTRATOR'
) WITH CHECK (
  recipient_id::text = current_setting('dealervan.actor_id', true)
  OR current_setting('dealervan.actor_role', true) = 'ADMINISTRATOR'
);
"""
    for statement in table_sql.split(';'):
        if statement.strip(): schema_editor.execute(statement)


class Migration(migrations.Migration):
    dependencies=[('audit','0002_audit_immutability'),('trips','0001_initial'),('notifications','0001_initial')]
    operations=[migrations.RunPython(enable_rls,migrations.RunPython.noop)]
