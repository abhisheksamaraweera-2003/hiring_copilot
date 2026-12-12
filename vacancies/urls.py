from django.urls import path

from . import views

app_name = "vacancies"

urlpatterns = [
    path("hiring-requests/my-requests/", views.my_requests, name="my_requests"),
    path("hiring-requests/new/", views.create_request, name="create_request"),
    path("hiring-requests/<int:pk>/edit/", views.edit_request, name="edit_request"),
    path("hiring-requests/review/", views.review_list, name="review_list"),
    path("hiring-requests/<int:pk>/review/", views.review_request, name="review_request"),

    path("vacancies/", views.vacancy_list, name="vacancy_list"),
    path("vacancies/new/<int:request_pk>/", views.create_vacancy, name="create_vacancy"),
    path("vacancies/<int:pk>/", views.vacancy_detail, name="vacancy_detail"),
    path("vacancies/<int:pk>/extract-skills/", views.extract_vacancy_skills, name="extract_skills"),
]