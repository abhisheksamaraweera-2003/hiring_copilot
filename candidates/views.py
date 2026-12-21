from django.shortcuts import get_object_or_404, render

from vacancies.models import Requirement, Rubric, Vacancy
from .matcher import match_cv

from vacancies.jd_reader import JDReadError, extract_text

from .anonymiser import anonymise, find_leaks
from .cv_scanner import remove_hidden, scan_cv

from django.contrib import messages
from django.shortcuts import redirect
from django.utils import timezone

from accounts.decorators import role_required
from accounts.notifications import notify, notify_role

from .forms import ApplicationForm, DecisionForm
from .models import Application, ShortlistDecision

from django.db.models import Count, F, Q

from .cv_profile import build_profile, fingerprint, profile_sections

import os
from django.http import FileResponse, Http404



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

@role_required("HR")
def vacancy_applications(request, pk):
    # HR only: all applications for one vacancy, oldest first. No names are shown.
    vacancy = get_object_or_404(Vacancy, pk=pk)
    applications = vacancy.applications.order_by(
        F("match_score").desc(nulls_last=True),   # highest score first; unmatched at the bottom
        "created_at",
    )
    return render(request, "candidates/vacancy_applications.html",
                  {"vacancy": vacancy, "applications": applications})

@role_required("HR")
def screening_list(request):
    # Open vacancies, each with its number of applications and how many are still new
    vacancies = (
        Vacancy.objects.filter(status__in=[Vacancy.Status.OPEN, Vacancy.Status.CLOSED])
        .annotate(
            total=Count("applications"),
            new=Count("applications",
                      filter=Q(applications__stage=Application.Stage.SUBMITTED)),
        )
        .order_by("-status", "-opened_at")   # "OPEN" sorts after "CLOSED", so -status puts open ones first
    )
    return render(request, "candidates/screening_list.html", {"vacancies": vacancies})

@role_required("HR")
def prepare_cvs(request, pk):
    """HR: read and anonymise every CV for this vacancy that hasn't been prepared yet."""
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if request.method != "POST":
        return redirect("candidates:vacancy_applications", pk=pk)

    done = failed = 0
    for app in vacancy.applications.filter(processed_at__isnull=True):   # only new ones
        try:
            with app.cv_file.open("rb") as cv:
                text = extract_text(cv)
                warnings, hidden = scan_cv(cv, text)          # look for tricks while the file is open
            text = remove_hidden(text, hidden)   # the AI never sees it (whole lines only, never inside words)
            app.anonymised_cv = anonymise(text, app.candidate)
            warnings += find_leaks(app.anonymised_cv, app.candidate)   # anything personal still left?
            app.profile = build_profile(app.anonymised_cv)       # split into sections (US20)
            app.cv_fingerprint = fingerprint(app.anonymised_cv)

            # the same CV content sent from a DIFFERENT account (the same person reusing it is fine)
            duplicates = Application.objects.filter(cv_fingerprint=app.cv_fingerprint).exclude(candidate=app.candidate)
            for other in duplicates:
                warnings.append(f"Same CV content as {other.reference}, sent from a different account.")
                reason = f"Same CV content as {app.reference}, sent from a different account."
                if reason not in other.flag_reasons:          # flag the other copy too, once
                    other.flagged = True
                    other.flag_reasons = (other.flag_reasons + "\n" + reason).strip()
                    other.flag_reviewed_by = None             # it needs a fresh HR check
                    other.flag_reviewed_at = None
                    other.save()
            app.flagged = bool(warnings)                       # True if any warning was found
            app.flag_reasons = "\n".join(warnings)
            app.flag_reviewed_by = None      # a new scan needs a new HR check
            app.flag_reviewed_at = None
            app.matched_at = None            # the CV changed, so it needs matching again
            app.cv_error = ""
            if app.stage == Application.Stage.SUBMITTED:
                app.stage = Application.Stage.UNDER_REVIEW
                notify(app.candidate, f"Your application for '{vacancy.title}' is now under review.")
            done += 1
        except JDReadError as error:
            app.cv_error = str(error)                 # e.g. "No text was found..."
            failed += 1
        except FileNotFoundError:
            app.cv_error = "The CV file is missing."
            failed += 1
        app.processed_at = timezone.now()
        app.save()

    if done or failed:
        messages.success(request, f"{done} CV(s) prepared. {failed} could not be read.")
    else:
        messages.info(request, "All CVs are already prepared.")
    return redirect("candidates:vacancy_applications", pk=pk)


@role_required("HR")
def application_detail(request, pk):
    """HR: one application. Shows the anonymised CV, the match, and the shortlisting decision."""
    app = get_object_or_404(Application.objects.select_related("vacancy", "candidate"), pk=pk)

    # a decision can be made once the CV is matched, and changed until interviews start
    can_decide = app.matched_at is not None and app.stage in (
        Application.Stage.UNDER_REVIEW, Application.Stage.SHORTLISTED)

    form = None
    if can_decide:
        if request.method == "POST":
            form = DecisionForm(request.POST, ai_level=app.match_level)
            if form.is_valid():
                _save_decision(request, app, form)
                return redirect("candidates:application_detail", pk=pk)
        else:
            form = DecisionForm(ai_level=app.match_level)

    return render(request, "candidates/application_detail.html", {
        "app": app,
        "sections": profile_sections(app.profile),
        "form": form,
        "decisions": app.decisions.select_related("decided_by"),
    })


def _save_decision(request, app, form):
    """Log the decision, update the application and tell the candidate."""
    decision = form.cleaned_data["decision"]
    ShortlistDecision.objects.create(
        application=app,
        decision=decision,
        ai_level=app.match_level,
        ai_score=app.match_score,
        agrees_with_ai=form.agrees_with_ai,
        reason=form.cleaned_data["reason"],
        decided_by=request.user,
    )

    if decision == ShortlistDecision.Decision.SHORTLIST:
        app.stage = Application.Stage.SHORTLISTED
        app.outcome = ""
        notify(app.candidate, f"Good news: you have been shortlisted for '{app.vacancy.title}'.")
    else:
        app.stage = Application.Stage.UNDER_REVIEW
        app.outcome = Application.Outcome.REJECTED
        notify(app.candidate, f"Thank you for applying for '{app.vacancy.title}'. "
                              "Unfortunately you have not been shortlisted this time.")
    app.save()
    messages.success(request, f"Decision saved for {app.reference}.")

@role_required("HR")
def review_flag(request, pk):
    """HR has read a flagged CV and lets it go to AI matching. A flagged CV is never rejected automatically."""
    app = get_object_or_404(Application, pk=pk)
    if request.method == "POST" and app.flagged and app.flag_reviewed_at is None:
        app.flag_reviewed_by = request.user
        app.flag_reviewed_at = timezone.now()
        app.save()
        messages.success(request, f"{app.reference} checked. It will now be included in AI matching.")
    return redirect("candidates:application_detail", pk=pk)

@role_required("HR")
def run_matching(request, pk):
    """HR: match every ready CV that hasn't been matched yet, using the vacancy's rubric."""
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if request.method != "POST":
        return redirect("candidates:vacancy_applications", pk=pk)

    requirements = list(vacancy.requirements.all())
    rubric = Rubric.objects.filter(vacancy=vacancy).first()
    weights = None  # None = the default weights, for vacancies published before rubrics existed
    if rubric:
        weights = {"must": rubric.must_weight, "nice": rubric.nice_weight,
                   "experience": rubric.experience_weight, "qualification": rubric.qualification_weight}
    job = f"{vacancy.title} ({vacancy.hiring_request.get_level_display()} level)"

    waiting = vacancy.applications.filter(matched_at__isnull=True)
    ready = [app for app in waiting if app.ready_for_matching]          # the rule from Change 2
    held = sum(1 for app in waiting if app.flagged and app.flag_reviewed_at is None)

    used_rules = False
    for app in ready:
        result, method = match_cv(app.profile, app.anonymised_cv, requirements, job, weights)
        app.match_score = result["score"]
        app.match_level = result["level"]
        app.match_summary = result["summary"]
        app.match_details = result["rows"]
        app.match_breakdown = result["breakdown"]
        app.match_method = method
        app.matched_at = timezone.now()
        app.save()
        used_rules = used_rules or method == "rules"

    if not ready:
        messages.info(request, "Nothing new to match. Prepare the CVs first.")
    elif used_rules:
        messages.warning(request, f"{len(ready)} CV(s) matched, some with the keyword backup because the AI was unavailable.")
    else:
        messages.success(request, f"{len(ready)} CV(s) matched by AI.")
    if held:
        messages.warning(request, f"{held} flagged CV(s) are waiting for HR review and were not matched.")
    return redirect("candidates:vacancy_applications", pk=pk)


@role_required("HR")
def original_cv(request, pk):
    """HR: the original CV file, only after shortlisting. Served through a login-protected view."""
    app = get_object_or_404(Application, pk=pk)
    if not app.identity_revealed:
        raise Http404("The original CV is only available after shortlisting.")
    extension = os.path.splitext(app.cv_file.name)[1]               # ".pdf" or ".docx"
    return FileResponse(app.cv_file.open("rb"), filename=f"{app.reference}{extension}")


@role_required("HR")
def decision_log(request):
    """HR: every shortlisting decision, newest first. ?show=overrides lists only the overrides."""
    decisions = ShortlistDecision.objects.select_related("application__vacancy", "decided_by")
    only_overrides = request.GET.get("show") == "overrides"
    if only_overrides:
        decisions = decisions.filter(agrees_with_ai=False)
    return render(request, "candidates/decision_log.html",
                  {"decisions": decisions, "only_overrides": only_overrides})

def job_description(request, pk):
    """The JD file of a vacancy. Anyone can read it while the job is open; HR can always read it.

    Files are sent through this view instead of a public media folder, so uploaded CVs
    (which are in the same folder) are never reachable by a direct link.
    """
    vacancy = get_object_or_404(Vacancy, pk=pk)
    is_hr = request.user.is_authenticated and request.user.role == "HR"
    if not vacancy.jd_file or not (vacancy.status == Vacancy.Status.OPEN or is_hr):
        raise Http404("Job description not available.")
    extension = os.path.splitext(vacancy.jd_file.name)[1]
    return FileResponse(vacancy.jd_file.open("rb"), filename=f"Job_description_{vacancy.pk}{extension}")
