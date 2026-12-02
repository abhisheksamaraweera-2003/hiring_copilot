from django.urls import path

from . import views

app_name = "vacancies"

urlpatterns = [
    path("my-requests/", views.my_requests, name="my_requests"),
    path("new/", views.create_request, name="create_request"),
    path("<int:pk>/edit/", views.edit_request, name="edit_request"),
    path("review/", views.review_list, name="review_list"),
    path("<int:pk>/review/", views.review_request, name="review_request"),
]