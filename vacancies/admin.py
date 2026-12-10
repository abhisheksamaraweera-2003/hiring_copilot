from django.contrib import admin

from .models import HiringRequest
from .models import HiringRequest, Requirement, Vacancy


@admin.register(HiringRequest)
class HiringRequestAdmin(admin.ModelAdmin):
    list_display = ("job_title", "department", "level", "headcount", "status", "requested_by", "created_at")
    list_filter = ("status", "level", "department")
    search_fields = ("job_title", "department")


class RequirementInline(admin.TabularInline):
    model = Requirement
    extra = 1


@admin.register(Vacancy)
class VacancyAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "is_client_project", "created_by", "opened_at")
    list_filter = ("status", "is_client_project")
    inlines = [RequirementInline]