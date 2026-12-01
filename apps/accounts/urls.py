from django.urls import path

from apps.accounts.views import (
    ChangePasswordView,
    LoginView,
    LogoutAllView,
    LogoutView,
    ProfileView,
    RegisterView,
)
from apps.accounts.views.auth import RefreshView

app_name = "accounts"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("token/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("logout-all/", LogoutAllView.as_view(), name="logout-all"),
    path("profile/", ProfileView.as_view(), name="profile"),
    path("password/change/", ChangePasswordView.as_view(), name="password-change"),
]
