from rest_framework.permissions import BasePermission


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(
            u
            and u.is_authenticated
            and u.is_active
            and u.status == "ACTIVE"
            and u.role == "ADMINISTRATOR"
        )


class IsActiveUser(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.status == "ACTIVE" and u.is_active)


class IsBrandAmbassador(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(
            u
            and u.is_authenticated
            and u.is_active
            and u.status == "ACTIVE"
            and u.role == "BRAND_AMBASSADOR"
        )


class IsDriver(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(
            u
            and u.is_authenticated
            and u.is_active
            and u.status == "ACTIVE"
            and u.role == "DRIVER"
        )
