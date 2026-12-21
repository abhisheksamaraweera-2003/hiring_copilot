from django.core.management.base import BaseCommand

from accounts.models import User

DEMO_PASSWORD = "Demo@12345"

DEMO_USERS = [
    ("demo_hr", User.Role.HR),
    ("demo_interviewer", User.Role.INTERVIEWER),
    ("demo_hiring_manager", User.Role.HIRING_MANAGER),
    ("demo_dept_manager", User.Role.DEPT_MANAGER),
    ("demo_candidate", User.Role.CANDIDATE),
    ("demo_client", User.Role.CLIENT),
    ("demo_management", User.Role.MANAGEMENT),
]

class Command(BaseCommand):
    help = "Create one demo account for each role (for development and demos only)."

    def handle(self, *args, **options):
        for username, role in DEMO_USERS:
            user, created = User.objects.get_or_create(username=username)
            user.role = role
            user.set_password(DEMO_PASSWORD)
            user.save()
            status = "Created" if created else "Updated"
            self.stdout.write(f"{status}: {username} ({user.get_role_display()})")

        self.stdout.write(self.style.SUCCESS(f"Done. Password for all demo accounts: {DEMO_PASSWORD}"))