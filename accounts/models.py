from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        HR = "HR", "HR / Recruiter"
        INTERVIEWER = "INTERVIEWER", "Interviewer"
        HIRING_MANAGER = "HIRING_MANAGER", "Hiring manager"
        DEPT_MANAGER = "DEPT_MANAGER", "Department manager"
        CANDIDATE = "CANDIDATE", "Candidate"
        CLIENT = "CLIENT", "Client"
        MANAGEMENT = "MANAGEMENT", "Management"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CANDIDATE
    )

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"