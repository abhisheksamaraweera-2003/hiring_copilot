from django import forms

from .models import HiringRequest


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