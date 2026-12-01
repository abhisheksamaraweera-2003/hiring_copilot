from django.contrib import admin

from .models import HiringRequest


@admin.register(HiringRequest)
class HiringRequestAdmin(admin.ModelAdmin):
    list_display = ("job_title", "department", "level", "headcount", "status", "requested_by", "created_at")
    list_filter = ("status", "level", "department")
    search_fields = ("job_title", "department")
