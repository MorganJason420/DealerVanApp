from django.db import connection

with connection.cursor() as cursor:
    cursor.execute(
        "SELECT relname, relrowsecurity, relforcerowsecurity, "
        "pg_get_userbyid(relowner) "
        "FROM pg_class WHERE relname = 'notifications_notification'"
    )
    print("NOTIFICATION TABLE:", cursor.fetchone())
