from django.conf import settings
from django.db import models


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

