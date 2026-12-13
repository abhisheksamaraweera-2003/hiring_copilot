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