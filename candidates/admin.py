from django.contrib import admin

from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "vacancy", "stage", "consent_given", "created_at")
    list_filter = ("stage", "vacancy")