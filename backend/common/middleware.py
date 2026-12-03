from django.db import connection


class ActorContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        actor_id = str(request.user.pk) if getattr(request, 'user', None) and request.user.is_authenticated else '0'
        actor_role = getattr(getattr(request, 'user', None), 'role', '')
        if connection.vendor == 'postgresql':
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('dealervan.actor_id', %s, true)", [actor_id])
                cursor.execute("SELECT set_config('dealervan.actor_role', %s, true)", [actor_role])
