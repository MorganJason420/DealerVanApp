from django.urls import path

from .views import *

urlpatterns = [
    path("register/", RegisterView.as_view()),
    path("login/", LoginView.as_view()),
    path("logout/", LogoutView.as_view()),
    path("me/", MeView.as_view()),
    path("password/change/", PasswordChangeView.as_view()),
    path("approvals/<int:pk>/", AccountApprovalView.as_view()),
]
