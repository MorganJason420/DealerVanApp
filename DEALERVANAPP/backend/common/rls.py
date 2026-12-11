from contextlib import contextmanager

from django.db import connection


@contextmanager
def unrestricted_visibility():
    """Lift PostgreSQL row-level security scoping for server-side integrity checks.

    Row-level security limits a Driver to their own trips, which also hides
    other drivers' trips from conflict checks made on that Driver's behalf.
    Inside this block the request is treated as Administrator-visible.

    Only use it for queries whose rows are never returned to the requester,
    such as ``.exists()`` conflict checks. The change is transaction-local and
    restored on exit, so it must run inside ``transaction.atomic()``.
    """
    if connection.vendor != "postgresql":
        yield
        return
    if not connection.in_atomic_block:
        raise RuntimeError("unrestricted_visibility() must be used inside transaction.atomic().")

    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('dealervan.actor_role', true)")
        previous_role = cursor.fetchone()[0] or ""
        cursor.execute("SELECT set_config('dealervan.actor_role', 'ADMINISTRATOR', true)")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('dealervan.actor_role', %s, true)", [previous_role])
