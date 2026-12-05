from django.db import connection


class ActorContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if connection.vendor != "postgresql":
            return self.get_response(request)

        self._set_actor("0", "")
        try:
            user = getattr(request, "user", None)
            if user and user.is_authenticated:
                self._set_actor(str(user.pk), getattr(user, "role", ""))
            return self.get_response(request)
        finally:
            self._set_actor("0", "")

    @staticmethod
    def _set_actor(actor_id, actor_role):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('dealervan.actor_id', %s, false), "
                "set_config('dealervan.actor_role', %s, false)",
                [actor_id, actor_role],
            )
