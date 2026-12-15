from django import forms

from vacancies.jd_reader import JDReadError, extract_text  # the same reader works for CVs

from .models import Application, ShortlistDecision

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

class DecisionForm(forms.Form):
    """HR's shortlisting decision. Going against the AI's suggestion needs a reason (US24, TC17)."""

    SHORTLIST = ShortlistDecision.Decision.SHORTLIST
    REJECT = ShortlistDecision.Decision.REJECT
    AI_SUGGESTS = {"STRONG": SHORTLIST, "LOW": REJECT}   # Partial: no suggestion, HR decides

    decision = forms.ChoiceField(
        choices=[(SHORTLIST, "Shortlist"), (REJECT, "Do not shortlist")],
        widget=forms.RadioSelect,
        label="Your decision",
    )
    reason = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}), label="Reason")

    def __init__(self, *args, ai_level="", **kwargs):
        super().__init__(*args, **kwargs)
        self.ai_suggestion = self.AI_SUGGESTS.get(ai_level)   # None for Partial
        self.agrees_with_ai = None

    def clean(self):
        cleaned = super().clean()
        decision = cleaned.get("decision")
        reason = (cleaned.get("reason") or "").strip()        # "   " counts as empty
        cleaned["reason"] = reason
        if self.ai_suggestion and decision:
            self.agrees_with_ai = decision == self.ai_suggestion
            if not self.agrees_with_ai and not reason:
                self.add_error("reason", "You are going against the AI's suggestion, so a reason is required.")
        return cleaned