from django.conf import settings
from django.db import models
from django.core.validators import FileExtensionValidator, MaxValueValidator


class HiringRequest(models.Model):
    class Level(models.TextChoices):
        SENIOR = "SENIOR", "Senior"
        INTERN = "INTERN", "Intern"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CHANGES = "CHANGES", "Changes requested"

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hiring_requests",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_requests",
    )
    department = models.CharField(max_length=100)
    job_title = models.CharField(max_length=150)
    level = models.CharField(max_length=10, choices=Level.choices)
    headcount = models.PositiveIntegerField(default=1)
    reason = models.TextField()
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    review_comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.job_title} ({self.get_status_display()})"

class Vacancy(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"

    hiring_request = models.OneToOneField(
        HiringRequest,
        on_delete=models.PROTECT,
        related_name="vacancy",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_vacancies",
    )
    title = models.CharField(max_length=150)
    jd_file = models.FileField(
        upload_to="job_descriptions/",
        validators=[FileExtensionValidator(["pdf", "docx"])],
    )
    is_client_project = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name_plural = "vacancies"

    def __str__(self):
          return f"{self.title} ({self.get_status_display()})"


class Requirement(models.Model):
    class Type(models.TextChoices):
        MUST = "MUST", "Must-have"
        NICE = "NICE", "Nice-to-have"

    class Source(models.TextChoices):
        AI = "AI", "Extracted by AI"
        RULES = "RULES", "Read by rule-based reader"
        HR = "HR", "Added by HR"

    vacancy = models.ForeignKey(
        Vacancy,
        on_delete=models.CASCADE,
        related_name="requirements",
    )
    skill = models.CharField(max_length=100)
    type = models.CharField(max_length=4, choices=Type.choices)
    source = models.CharField(max_length=5, choices=Source.choices, default=Source.HR)

    def __str__(self):
        return self.skill


class Rubric(models.Model):
    """How much each part of the CV match counts for one vacancy. Set by HR; must total 100%."""

    vacancy = models.OneToOneField(Vacancy, on_delete=models.CASCADE, related_name="rubric")
    must_weight = models.PositiveSmallIntegerField(default=50, validators=[MaxValueValidator(100)])
    nice_weight = models.PositiveSmallIntegerField(default=20, validators=[MaxValueValidator(100)])
    experience_weight = models.PositiveSmallIntegerField(default=20, validators=[MaxValueValidator(100)])
    qualification_weight = models.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(100)])
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def total(self):
        return self.must_weight + self.nice_weight + self.experience_weight + self.qualification_weight

    def __str__(self):
        return f"Rubric for {self.vacancy.title}"
