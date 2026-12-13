from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="accounts/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("hr-test/", views.hr_test, name="hr_test"),
    path("notifications/", views.notification_list, name="notifications"),
    path("register/", views.register, name="register"),
]
