from django import forms

from vacancies.jd_reader import JDReadError, extract_text  # the same reader works for CVs

from .models import Application


class ApplicationForm(forms.ModelForm):
    # not a database field: a tick box the candidate must tick before applying
    consent = forms.BooleanField(
        required=True,
        label="I have read the notice above and agree to my CV being processed as described.",
    )

    class Meta:
        model = Application
        fields = ["cv_file"]
        labels = {"cv_file": "Your CV (PDF or DOCX, max 5 MB)"}

    def clean_cv_file(self):
        cv_file = self.cleaned_data["cv_file"]

        # size limit (file safety requirement)
        if cv_file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The file is too large. The maximum size is 5 MB.")

        # make sure we can read text from it (a scanned image can't be screened)
        try:
            extract_text(cv_file)
        except JDReadError as error:
            raise forms.ValidationError(str(error))

        return cv_file