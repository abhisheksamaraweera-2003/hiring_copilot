import os
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models

from vacancies.models import Vacancy


def cv_upload_path(instance, filename):
    """Save each CV with a random name, e.g. cvs/3f9a...c1.pdf.

    CV file names often contain the candidate's name, so we never keep them.
    """
    extension = os.path.splitext(filename)[1].lower()  # ".pdf" or ".docx"
    return f"cvs/{uuid.uuid4().hex}{extension}"


class Application(models.Model):
    class Stage(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        INTERVIEW = "INTERVIEW", "Interview"
        DECISION = "DECISION", "Decision made"

    class Outcome(models.TextChoices):
        HIRED = "HIRED", "Hired"
        REJECTED = "REJECTED", "Not successful"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    class Level(models.TextChoices):
        STRONG = "STRONG", "Strong"
        PARTIAL = "PARTIAL", "Partial"
        LOW = "LOW", "Low"

    vacancy = models.ForeignKey(
        Vacancy,
        on_delete=models.PROTECT,  # a vacancy with applications can't be deleted by accident
        related_name="applications",
    )
    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,  # "Delete my account" removes the candidate's applications too
        related_name="applications",
    )
    cv_file = models.FileField(
        upload_to=cv_upload_path,
        validators=[FileExtensionValidator(["pdf", "docx"])],
    )
    consent_given = models.BooleanField(default=False)
    consent_at = models.DateTimeField(null=True, blank=True)  # when the candidate agreed
    stage = models.CharField(max_length=20, choices=Stage.choices, default=Stage.SUBMITTED)
    outcome = models.CharField(max_length=10, choices=Outcome.choices, blank=True)  # empty until decided
    created_at = models.DateTimeField(auto_now_add=True)

        # --- CV screening (filled in when HR clicks "Prepare CVs") ---
    anonymised_cv = models.TextField(blank=True)              # CV text with personal details removed
    cv_error = models.CharField(max_length=255, blank=True)   # why the CV couldn't be read, if it failed
    processed_at = models.DateTimeField(null=True, blank=True)

    flagged = models.BooleanField(default=False)          # True if the scan found something suspicious
    flag_reasons = models.TextField(blank=True)           # what was found, one reason per line

    flag_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,     # if that HR account is deleted, keep the record
        null=True, blank=True,
        related_name="reviewed_flags",
    )
    flag_reviewed_at = models.DateTimeField(null=True, blank=True)   # when HR checked the flagged CV
    profile = models.JSONField(default=dict, blank=True)                          # CV split into sections
    cv_fingerprint = models.CharField(max_length=64, blank=True, db_index=True)   # same content = same code

    # --- AI matching (filled in when HR clicks "Run AI matching") ---
    match_level = models.CharField(max_length=10, choices=Level.choices, blank=True)
    match_score = models.PositiveSmallIntegerField(null=True, blank=True)    # 0–100
    match_summary = models.TextField(blank=True)                             # AI's short explanation
    match_details = models.JSONField(default=list, blank=True)               # one row per skill + experience + qualifications
    match_breakdown = models.JSONField(default=dict, blank=True)             # each rubric part: weight and %
    match_method = models.CharField(max_length=5, blank=True)                # "ai" or "rules"
    matched_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # the database itself refuses a second application to the same job
            models.UniqueConstraint(fields=["vacancy", "candidate"], name="one_application_per_job"),
        ]

    def __str__(self):
        return f"{self.candidate.username} → {self.vacancy.title}"

    def progress_steps(self):
        """Each stage with its status: done, current or todo (for the stepper)."""
        stages = self.Stage.choices                       # [("SUBMITTED", "Submitted"), ...]
        current = [value for value, label in stages].index(self.stage)
        steps = []
        for i, (value, label) in enumerate(stages):
            if i < current:
                status = "done"        # already passed
            elif i == current:
                status = "current"     # where the application is now
            else:
                status = "todo"        # not reached yet
            steps.append((label, status))
        return steps
    
    @property
    def reference(self):
        """Anonymous ID HR sees instead of the name, e.g. APP-0003."""
        return f"APP-{self.pk:04d}"

    @property
    def ready_for_matching(self):
        """True if the CV was read without errors, and is either clean or already checked by HR."""
        if not self.processed_at or self.cv_error:
            return False
        return not self.flagged or self.flag_reviewed_at is not None

    @property
    def identity_revealed(self):
        """HR only sees the name and original CV after shortlisting (screening stays blind)."""
        return (self.stage in (self.Stage.SHORTLISTED, self.Stage.INTERVIEW, self.Stage.DECISION)
                and self.outcome != self.Outcome.REJECTED)


class ShortlistDecision(models.Model):
    """Audit log: every shortlisting decision HR makes, and whether it agreed with the AI (US24)."""

    class Decision(models.TextChoices):
        SHORTLIST = "SHORTLIST", "Shortlisted"
        REJECT = "REJECT", "Not shortlisted"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="decisions")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    ai_level = models.CharField(max_length=10, blank=True)               # what the AI said at the time
    ai_score = models.PositiveSmallIntegerField(null=True, blank=True)
    agrees_with_ai = models.BooleanField(null=True)                      # None = AI gave no suggestion (Partial)
    reason = models.TextField(blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, related_name="shortlist_decisions")
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-decided_at"]   # newest first

    def __str__(self):
        return f"{self.application.reference}: {self.get_decision_display()}"