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

    path("vacancies/<int:pk>/skills/add/", views.add_skill, name="add_skill"),
    path("vacancies/<int:pk>/skills/<int:req_pk>/remove/", views.remove_skill, name="remove_skill"),
    path("vacancies/<int:pk>/skills/<int:req_pk>/toggle/", views.toggle_skill_type, name="toggle_skill_type"),
    path("vacancies/<int:pk>/publish/", views.publish_vacancy, name="publish_vacancy"),
    path("vacancies/<int:pk>/rubric/", views.edit_rubric, name="edit_rubric"),
    path("vacancies/<int:pk>/close/", views.close_vacancy, name="close_vacancy"),
    path("vacancies/<int:pk>/reopen/", views.reopen_vacancy, name="reopen_vacancy"),
]