from django import forms

from .models import HiringRequest, Vacancy


class HiringRequestForm(forms.ModelForm):
    class Meta:
        model = HiringRequest
        fields = ["job_title", "department", "level", "headcount", "reason"]
        labels = {
            "reason": "Justification",
        }
        widgets = {
            "reason": forms.Textarea(attrs={"rows": 4}),
        }

    def clean_headcount(self):
        headcount = self.cleaned_data["headcount"]
        if headcount < 1:
            raise forms.ValidationError("Headcount must be at least 1.")
        return headcount

class VacancyForm(forms.ModelForm):
    class Meta:
        model = Vacancy
        fields = ["title", "jd_file", "is_client_project"]
        labels = {
            "jd_file": "Job description (PDF or DOCX, max 5 MB)",
            "is_client_project": "This role is for a client project",
        }

    def clean_jd_file(self):
        jd_file = self.cleaned_data["jd_file"]
        if jd_file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The file is too large. The maximum size is 5 MB.")
        return jd_file