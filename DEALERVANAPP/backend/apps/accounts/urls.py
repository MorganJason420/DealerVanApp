from django.urls import path

from .views import (
    AccountApprovalView,
    AdministratorPasswordResetView,
    AdminUserDetailView,
    AdminUserHistoryView,
    AdminUserListCreateView,
    LoginView,
    LogoutView,
    MeView,
    PasswordChangeView,
    RegisterView,
    csrf_token_view,
)

urlpatterns = [
    path("csrf-token/", csrf_token_view, name="csrf_token"),
    path("users/", AdminUserListCreateView.as_view(), name="administrator-user-list"),
    path("users/<int:pk>/", AdminUserDetailView.as_view(), name="administrator-user-detail"),
    path("users/<int:pk>/history/", AdminUserHistoryView.as_view(), name="administrator-user-history"),
    path("register/", RegisterView.as_view()),
    path("login/", LoginView.as_view()),
    path("logout/", LogoutView.as_view()),
    path("me/", MeView.as_view()),
    path("password/change/", PasswordChangeView.as_view()),
    path("users/<int:pk>/password-reset/", AdministratorPasswordResetView.as_view()),
    path("approvals/<int:pk>/", AccountApprovalView.as_view()),
]
