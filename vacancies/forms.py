from django import forms

from .jd_reader import JDReadError, extract_text
from .models import HiringRequest, Requirement, Rubric, Vacancy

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

        # limit the size to 5 MB (file safety requirement)
        if jd_file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The file is too large. The maximum size is 5 MB.")

        # make sure we can actually read text from it before saving
        try:
            extract_text(jd_file)
        except JDReadError as error:
            raise forms.ValidationError(str(error))  # show our friendly message under the field

        return jd_file

class RequirementForm(forms.ModelForm):
    """Small form HR uses to add one skill by hand."""

    class Meta:
        model = Requirement
        fields = ["skill", "type"]  # source is set to "HR" in the view, not chosen by the user
        labels = {"skill": "New skill", "type": "Type"}


class RubricForm(forms.ModelForm):
    """HR sets how much each part of the CV match counts (US19)."""

    class Meta:
        model = Rubric
        fields = ["must_weight", "nice_weight", "experience_weight", "qualification_weight"]
        labels = {
            "must_weight": "Must-have skills",
            "nice_weight": "Nice-to-have skills",
            "experience_weight": "Relevant experience",
            "qualification_weight": "Qualifications and certificates",
        }

    def clean(self):
        """Check all four fields together: they must add up to exactly 100."""
        cleaned = super().clean()
        weights = [cleaned.get(field) for field in self.Meta.fields]
        if None in weights:
            return cleaned  # a field is empty or invalid and already has its own error
        total = sum(weights)
        if total != 100:
            raise forms.ValidationError(f"The weights add up to {total}%. They must total exactly 100%.")
        return cleaned
