from django.urls import path

from . import views

app_name = "candidates"

urlpatterns = [
    path("jobs/", views.job_list, name="job_list"),
    path("jobs/<int:pk>/", views.job_detail, name="job_detail"),
    path("jobs/<int:pk>/apply/", views.apply, name="apply"),
    path("my-applications/", views.my_applications, name="my_applications"),
    path("vacancies/<int:pk>/applications/", views.vacancy_applications, name="vacancy_applications"),
    path("screening/", views.screening_list, name="screening_list"),
    path("vacancies/<int:pk>/prepare-cvs/", views.prepare_cvs, name="prepare_cvs"),
    path("applications/<int:pk>/", views.application_detail, name="application_detail"),
    path("applications/<int:pk>/review-flag/", views.review_flag, name="review_flag"),
    path("vacancies/<int:pk>/run-matching/", views.run_matching, name="run_matching"),
    path("applications/<int:pk>/original-cv/", views.original_cv, name="original_cv"),
    path("decisions/", views.decision_log, name="decision_log"),
    path("jobs/<int:pk>/description/", views.job_description, name="job_description"),
]
