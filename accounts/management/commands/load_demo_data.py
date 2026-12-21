"""Fill an empty database with FICTIONAL demo data, so the hosted site has something to show.

Run after create_demo_users:   python manage.py load_demo_data
Safe to run twice: anything that already exists is skipped.

Creates:
  - hiring requests from demo_dept_manager (approved, pending and "changes requested")
  - 4 open vacancies with job descriptions, skills (AI or rule-based reader) and a rubric
  - fictional candidates who have applied with the test CVs in demo_data/cvs
CV screening (Prepare CVs, Run AI matching, shortlisting) is left for HR to do live in the demo.
"""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import User
from candidates.models import Application
from vacancies.ai_service import extract_skills
from vacancies.jd_reader import extract_text
from vacancies.models import HiringRequest, Requirement, Rubric, Vacancy

DATA = Path(settings.BASE_DIR) / "demo_data"
PASSWORD = "Demo@12345"

# (job title, department, level, reason, JD file, client project?, rubric weights or None for default)
VACANCIES = [
    ("Junior Python Developer", "Engineering", "INTERN", "Two developers are joining the new client portal project.",
     "JD_Junior_Python_Developer.docx", False, None),
    ("Senior Data Engineer", "Data Platform", "SENIOR", "We need someone to lead the move of our data pipelines to the cloud.",
     "JD_Senior_Data_Engineer.docx", True, (40, 15, 35, 10)),
    ("Software Engineering Intern", "Engineering", "INTERN", "Our six-month internship programme starts next quarter.",
     "JD_Software_Engineering_Intern.pdf", False, (50, 20, 10, 20)),
    ("QA Automation Engineer", "Quality Assurance", "SENIOR", "Manual regression testing is slowing down every release.",
     "JD_QA_Automation_Engineer.pdf", False, None),
]

# requests that show the rest of the approval workflow (no vacancy yet)
OTHER_REQUESTS = [
    ("Mobile App Developer", "Engineering", "SENIOR", "Customers keep asking for a mobile app.", "PENDING", ""),
    ("UI/UX Designer", "Product", "SENIOR", "Our screens need a consistent design.", "CHANGES",
     "Please explain why this cannot be covered by the current product team."),
]

# (username, first name, last name, CV file, vacancy title)
APPLICANTS = [
    ("kasun_test", "Kasun", "Perera", "CV_Kasun_Perera_JuniorPython_Strong.docx", "Junior Python Developer"),
    ("ishara_test", "Ishara", "Fernando", "CV_Ishara_Fernando_JuniorPython_Partial.pdf", "Junior Python Developer"),
    ("chamara_test", "Chamara", "Dissanayake", "CV_TEST_TextBox_Skills_JuniorPython.docx", "Junior Python Developer"),
    ("dinesh_test", "Dinesh", "Jayawardena", "CV_Dinesh_Jayawardena_DataEngineer_Strong.pdf", "Senior Data Engineer"),
    ("nadeesha_test", "Nadeesha", "Silva", "CV_Nadeesha_Silva_DataEngineer_Partial.docx", "Senior Data Engineer"),
    ("tharindu_test", "Tharindu", "Bandara", "CV_Tharindu_Bandara_Intern_Strong.docx", "Software Engineering Intern"),
    ("sachini_test", "Sachini", "Wickramasinghe", "CV_Sachini_Wickramasinghe_Intern_Partial.pdf", "Software Engineering Intern"),
    ("ruwan_test", "Ruwan", "Gunasekara", "CV_Ruwan_Gunasekara_QA_Strong.pdf", "QA Automation Engineer"),
    ("malsha_test", "Malsha", "Rathnayake", "CV_Malsha_Rathnayake_QA_Partial.docx", "QA Automation Engineer"),
    ("amila_test", "Amila", "Dias", "CV_TEST_Hidden_Text_QA_Tampered.pdf", "QA Automation Engineer"),  # tampered CV
]


class Command(BaseCommand):
    help = "Load fictional demo vacancies, candidates and applications (for the hosted demo only)."

    def handle(self, *args, **options):
        try:
            hr = User.objects.get(username="demo_hr")
            manager = User.objects.get(username="demo_dept_manager")
        except User.DoesNotExist:
            raise CommandError("Run 'python manage.py create_demo_users' first.")

        now = timezone.now()
        for title, dept, level, reason, jd, client, weights in VACANCIES:
            if Vacancy.objects.filter(title=title).exists():
                self.stdout.write(f"Skipped (already there): {title}")
                continue
            request = HiringRequest.objects.create(
                requested_by=manager, reviewed_by=hr, department=dept, job_title=title, level=level,
                headcount=1, reason=reason, status=HiringRequest.Status.APPROVED)
            vacancy = Vacancy(hiring_request=request, created_by=hr, title=title, is_client_project=client)
            with open(DATA / "job_descriptions" / jd, "rb") as f:
                vacancy.jd_file.save(jd, File(f), save=False)
            vacancy.save()

            # skills, exactly as HR's "Extract skills" button does it
            with vacancy.jd_file.open("rb") as f:
                skills, method = extract_skills(extract_text(f))
            source = Requirement.Source.AI if method == "ai" else Requirement.Source.RULES
            for skill in skills["must"]:
                Requirement.objects.create(vacancy=vacancy, skill=skill, type=Requirement.Type.MUST, source=source)
            for skill in skills["nice"]:
                Requirement.objects.create(vacancy=vacancy, skill=skill, type=Requirement.Type.NICE, source=source)

            rubric = Rubric(vacancy=vacancy, updated_by=hr)
            if weights:
                rubric.must_weight, rubric.nice_weight, rubric.experience_weight, rubric.qualification_weight = weights
            rubric.save()

            vacancy.status = Vacancy.Status.OPEN
            vacancy.opened_at = now
            vacancy.save()
            self.stdout.write(f"Vacancy: {title} ({len(skills['must'])} must-have, {len(skills['nice'])} nice-to-have, read by {method})")

        for title, dept, level, reason, status, comment in OTHER_REQUESTS:
            _, created = HiringRequest.objects.get_or_create(
                job_title=title,
                defaults=dict(requested_by=manager, department=dept, level=level, headcount=1, reason=reason,
                              status=status, review_comment=comment, reviewed_by=hr if status != "PENDING" else None))
            self.stdout.write(f"Hiring request: {title} ({status})" + ("" if created else " - already there"))

        for username, first, last, cv, title in APPLICANTS:
            user, created = User.objects.get_or_create(
                username=username, defaults=dict(first_name=first, last_name=last, email=f"{username}@example.com",
                                                 role=User.Role.CANDIDATE))
            if created:
                user.set_password(PASSWORD)
                user.save()
            vacancy = Vacancy.objects.get(title=title)
            if Application.objects.filter(vacancy=vacancy, candidate=user).exists():
                continue
            app = Application(vacancy=vacancy, candidate=user, consent_given=True, consent_at=now)
            with open(DATA / "cvs" / cv, "rb") as f:
                app.cv_file.save(cv, File(f), save=False)
            app.save()
            self.stdout.write(f"Application: {username} -> {title}")

        self.stdout.write(self.style.SUCCESS(
            f"Done. All demo and candidate accounts use the password {PASSWORD}. "
            "Log in as demo_hr and use Screening to prepare and match the CVs."))
