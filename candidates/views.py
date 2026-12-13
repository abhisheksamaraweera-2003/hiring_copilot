from django.shortcuts import get_object_or_404, render

from vacancies.models import Requirement, Vacancy\

from django.contrib import messages
from django.shortcuts import redirect
from django.utils import timezone

from accounts.decorators import role_required
from accounts.notifications import notify, notify_role

from .forms import ApplicationForm
from .models import Application


def job_list(request):
    """Public list of open vacancies (no login needed)."""
    jobs = (
        Vacancy.objects.filter(status=Vacancy.Status.OPEN)
        .select_related("hiring_request")  # get each job's hiring request in the same query
        .order_by("-opened_at")            # newest jobs first
    )
    return render(request, "candidates/job_list.html", {"jobs": jobs})


def job_detail(request, pk):
    """Public page for one open vacancy."""
    # only OPEN vacancies can be seen; drafts and closed ones give "Page not found"
    job = get_object_or_404(Vacancy, pk=pk, status=Vacancy.Status.OPEN)

    # if a logged-in candidate has already applied, find their application
    application = None
    if request.user.is_authenticated:
        application = Application.objects.filter(vacancy=job, candidate=request.user).first()

    return render(
        request,
        "candidates/job_detail.html",
        {
            "job": job,
            "must_skills": job.requirements.filter(type=Requirement.Type.MUST),
            "nice_skills": job.requirements.filter(type=Requirement.Type.NICE),
            "application": application,
        },
    )

@role_required("CANDIDATE")
def apply(request, pk):
    """A candidate reads the notice, gives consent and uploads their CV."""
    job = get_object_or_404(Vacancy, pk=pk, status=Vacancy.Status.OPEN)

    # one application per job: send them back if they've already applied
    if Application.objects.filter(vacancy=job, candidate=request.user).exists():
        messages.info(request, "You've already applied for this job.")
        return redirect("candidates:my_applications")
    
    if request.method == "POST":
        form = ApplicationForm(request.POST, request.FILES)  # request.FILES holds the CV
        if form.is_valid():
            application = form.save(commit=False)
            application.vacancy = job
            application.candidate = request.user
            application.consent_given = True       # the form only validates if the box is ticked
            application.consent_at = timezone.now()
            application.save()

            # tell the candidate and HR
            notify(request.user, f"Your application for '{job.title}' was received.")
            notify_role("HR", f"New application for '{job.title}'.")

            messages.success(request, "Your application was submitted. Good luck!")
            return redirect("candidates:job_detail", pk=pk)
    else:
        form = ApplicationForm()

    return render(request, "candidates/apply.html", {"job": job, "form": form})

@role_required("CANDIDATE")
def my_applications(request):
    # Only this candidate's applications (via related_name), newest first
    applications = (request.user.applications
                    .select_related("vacancy")        # fetch the job in the same query
                    .order_by("-created_at"))
    return render(request, "candidates/my_applications.html",
                  {"applications": applications})