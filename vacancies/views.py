from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required

from .forms import HiringRequestForm, RequirementForm, RubricForm, VacancyForm
from .models import HiringRequest, Requirement, Rubric, Vacancy
from accounts.notifications import notify, notify_role
from .jd_reader import JDReadError, extract_text
from .ai_service import extract_skills
from django.utils import timezone  # for the publish date and time


@role_required("DEPT_MANAGER")
def my_requests(request):
    requests = HiringRequest.objects.filter(requested_by=request.user)
    return render(request, "vacancies/my_requests.html", {"requests": requests})


@role_required("DEPT_MANAGER")
def create_request(request):
    if request.method == "POST":
        form = HiringRequestForm(request.POST)
        if form.is_valid():
            hiring_request = form.save(commit=False)
            hiring_request.requested_by = request.user
            hiring_request.status = HiringRequest.Status.PENDING
            hiring_request.save()
            notify_role(
                "HR",
                f"New hiring request: {hiring_request.job_title} from {request.user.username}.",
            )

            messages.success(request, "Your hiring request was submitted to HR.")
            return redirect("vacancies:my_requests")
    else:
        form = HiringRequestForm()

    return render(request, "vacancies/request_form.html", {"form": form, "title": "Submit a hiring request"})


@role_required("DEPT_MANAGER")
def edit_request(request, pk):
    hiring_request = get_object_or_404(HiringRequest, pk=pk, requested_by=request.user)

    if hiring_request.status != HiringRequest.Status.CHANGES:
        messages.error(request, "You can only edit a request when HR has asked for changes.")
        return redirect("vacancies:my_requests")

    if request.method == "POST":
        form = HiringRequestForm(request.POST, instance=hiring_request)
        if form.is_valid():
            hiring_request = form.save(commit=False)
            hiring_request.status = HiringRequest.Status.PENDING
            hiring_request.save()
            notify_role(
                "HR",
                f"Hiring request resubmitted: {hiring_request.job_title} from {request.user.username}.",
            )
            messages.success(request, "Your request was resubmitted to HR.")
            return redirect("vacancies:my_requests")
    else:
        form = HiringRequestForm(instance=hiring_request)

    return render(
        request,
        "vacancies/request_form.html",
        {"form": form, "title": "Edit and resubmit request", "hiring_request": hiring_request},
    )

@role_required("HR")
def review_list(request):
    status = request.GET.get("status", "PENDING")

    if status == "ALL":
        requests = HiringRequest.objects.all()
    else:
        requests = HiringRequest.objects.filter(status=status)

    return render(
        request,
        "vacancies/review_list.html",
        {"requests": requests, "status": status, "statuses": HiringRequest.Status.choices},
    )

@role_required("HR")
def review_request(request, pk):
    hiring_request = get_object_or_404(HiringRequest, pk=pk)

    if request.method == "POST":
        if hiring_request.status != HiringRequest.Status.PENDING:
            messages.error(request, "This request has already been reviewed.")
            return redirect("vacancies:review_list")

        decision = request.POST.get("decision")
        comment = request.POST.get("comment", "").strip()

        decisions = {
            "approve": HiringRequest.Status.APPROVED,
            "reject": HiringRequest.Status.REJECTED,
            "changes": HiringRequest.Status.CHANGES,
        }

        if decision not in decisions:
            messages.error(request, "Please choose a decision.")
        elif decision in ("reject", "changes") and not comment:
            messages.error(request, "Please add a comment explaining why.")
        else:
            hiring_request.status = decisions[decision]
            hiring_request.review_comment = comment
            hiring_request.reviewed_by = request.user
            hiring_request.save()
            message = f"Your hiring request '{hiring_request.job_title}' was {hiring_request.get_status_display().lower()}."
            if comment:
                message += f" Comment: {comment}"
            notify(hiring_request.requested_by, message[:255])
            notify_role(
                "HR",
                f"Hiring request updated: {hiring_request.job_title} from {hiring_request.requested_by.username}.",
            )
            messages.success(request, f"Request {hiring_request.get_status_display().lower()}.")
            return redirect("vacancies:review_list")

    return render(request, "vacancies/review_detail.html", {"hiring_request": hiring_request})

@role_required("HR")
def vacancy_list(request):
    vacancies = Vacancy.objects.all()
    waiting = HiringRequest.objects.filter(
        status=HiringRequest.Status.APPROVED,
        vacancy__isnull=True,
    )
    return render(request, "vacancies/vacancy_list.html", {"vacancies": vacancies, "waiting": waiting})


@role_required("HR")
def create_vacancy(request, request_pk):
    hiring_request = get_object_or_404(
        HiringRequest,
        pk=request_pk,
        status=HiringRequest.Status.APPROVED,
    )

    if Vacancy.objects.filter(hiring_request=hiring_request).exists():
        messages.error(request, "A vacancy already exists for this hiring request.")
        return redirect("vacancies:vacancy_list")

    if request.method == "POST":
        form = VacancyForm(request.POST, request.FILES)
        if form.is_valid():
            vacancy = form.save(commit=False)
            vacancy.hiring_request = hiring_request
            vacancy.created_by = request.user
            vacancy.save()
            notify(
                hiring_request.requested_by,
                f"A vacancy was created for your request '{hiring_request.job_title}'.",
            )
            messages.success(request, "Vacancy created as a draft.")
            return redirect("vacancies:vacancy_detail", pk=vacancy.pk)
    else:
        form = VacancyForm(initial={"title": hiring_request.job_title})

    return render(
        request,
        "vacancies/vacancy_form.html",
        {"form": form, "hiring_request": hiring_request},
    )

@role_required("HR")
def vacancy_detail(request, pk):
    vacancy = get_object_or_404(Vacancy, pk=pk)

    # read the JD text so HR can check it (and so we know it works before AI extraction)
    jd_text = ""
    jd_error = ""
    try:
        jd_text = extract_text(vacancy.jd_file)
    except JDReadError as error:
        jd_error = str(error)

    return render(
        request,
        "vacancies/vacancy_detail.html",
        {
            "vacancy": vacancy,
            "requirements": vacancy.requirements.all(),  # the vacancy's skills
            "jd_text": jd_text,
            "jd_error": jd_error,
            "skill_form": RequirementForm(),  # empty form for adding a skill
            "rubric": Rubric.objects.filter(vacancy=vacancy).first(),  # None if not set yet
        },
    )

@role_required("HR")
def extract_vacancy_skills(request, pk):
    """Run AI skill extraction for a draft vacancy (POST only)."""
    vacancy = get_object_or_404(Vacancy, pk=pk)

    if request.method != "POST":
        return redirect("vacancies:vacancy_detail", pk=pk)  # only the button can trigger this

    if vacancy.status != Vacancy.Status.DRAFT:
        messages.error(request, "Skills can only be extracted while the vacancy is a draft.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    # 1. get the JD text
    try:
        jd_text = extract_text(vacancy.jd_file)
    except JDReadError as error:
        messages.error(request, str(error))
        return redirect("vacancies:vacancy_detail", pk=pk)

    # 2. ask the AI (or the backup reader) for the skills
    skills, method = extract_skills(jd_text)

    # ⬇ CHANGED: 3. save the skills with an honest label of where they came from
    if method == "ai":
        source = Requirement.Source.AI
    else:
        source = Requirement.Source.RULES

    # replace old automatic suggestions (AI or rule-based), but keep skills HR added by hand
    vacancy.requirements.filter(
        source__in=[Requirement.Source.AI, Requirement.Source.RULES]
    ).delete()

    for skill in skills["must"]:
        Requirement.objects.create(
            vacancy=vacancy, skill=skill, type=Requirement.Type.MUST, source=source
        )
    for skill in skills["nice"]:
        Requirement.objects.create(
            vacancy=vacancy, skill=skill, type=Requirement.Type.NICE, source=source
        )
    # ⬆ END OF CHANGED PART

    # 4. tell HR what happened
    total = len(skills["must"]) + len(skills["nice"])
    if method == "ai":
        messages.success(request, f"The AI suggested {total} skills. Please review them.")
    else:
        messages.warning(
            request,
            f"The AI service isn't set up or didn't respond, so {total} skills were read "
            "with the simple rule-based reader. Please check them carefully.",
        )
    return redirect("vacancies:vacancy_detail", pk=pk)

def _editable_vacancy(request, pk):
    """Return the vacancy if it can still be edited (POST + draft), otherwise None.

    A small helper so every edit view doesn't repeat the same checks.
    """
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if request.method != "POST":
        return None  # changes only come from form buttons
    if vacancy.status != Vacancy.Status.DRAFT:
        messages.error(request, "This vacancy is published, so its skills can't be changed.")
        return None
    return vacancy


@role_required("HR")
def add_skill(request, pk):
    """HR adds one skill by hand."""
    vacancy = _editable_vacancy(request, pk)
    if vacancy is None:
        return redirect("vacancies:vacancy_detail", pk=pk)

    form = RequirementForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please enter a skill name and choose a type.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    skill_name = form.cleaned_data["skill"].strip()

    # don't allow the same skill twice (ignoring capital letters)
    if vacancy.requirements.filter(skill__iexact=skill_name).exists():
        messages.error(request, f"'{skill_name}' is already in the list.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    requirement = form.save(commit=False)
    requirement.skill = skill_name
    requirement.vacancy = vacancy
    requirement.source = Requirement.Source.HR  # always labelled as added by HR
    requirement.save()
    messages.success(request, f"Added '{skill_name}'.")
    return redirect("vacancies:vacancy_detail", pk=pk)


@role_required("HR")
def remove_skill(request, pk, req_pk):
    """HR removes one skill."""
    vacancy = _editable_vacancy(request, pk)
    if vacancy is None:
        return redirect("vacancies:vacancy_detail", pk=pk)

    # the skill must belong to THIS vacancy (stops editing other vacancies via the URL)
    requirement = get_object_or_404(Requirement, pk=req_pk, vacancy=vacancy)
    skill_name = requirement.skill
    requirement.delete()
    messages.success(request, f"Removed '{skill_name}'.")
    return redirect("vacancies:vacancy_detail", pk=pk)


@role_required("HR")
def publish_vacancy(request, pk):
    """HR publishes the vacancy so candidates can see it."""
    vacancy = _editable_vacancy(request, pk)
    if vacancy is None:
        return redirect("vacancies:vacancy_detail", pk=pk)

    # a vacancy needs at least one must-have skill, or CV matching has nothing to check
    if not vacancy.requirements.filter(type=Requirement.Type.MUST).exists():
        messages.error(request, "Add at least one must-have skill before publishing.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    # every candidate must be scored with the same rubric, so it has to exist before publishing
    if not Rubric.objects.filter(vacancy=vacancy).exists():
        messages.error(request, "Set the rubric (score weights) before publishing.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    vacancy.status = Vacancy.Status.OPEN
    vacancy.opened_at = timezone.now()  # used later for the time-to-hire report
    vacancy.save()

    notify(
        vacancy.hiring_request.requested_by,
        f"The vacancy '{vacancy.title}' is now open for applications.",
    )
    messages.success(request, "Vacancy published. Candidates can now apply.")
    return redirect("vacancies:vacancy_detail", pk=pk)

@role_required("HR")
def toggle_skill_type(request, pk, req_pk):
    """HR switches a skill between must-have and nice-to-have."""
    vacancy = _editable_vacancy(request, pk)
    if vacancy is None:
        return redirect("vacancies:vacancy_detail", pk=pk)

    requirement = get_object_or_404(Requirement, pk=req_pk, vacancy=vacancy)

    if requirement.type == Requirement.Type.MUST:
        requirement.type = Requirement.Type.NICE
    else:
        requirement.type = Requirement.Type.MUST
    requirement.save()

    messages.success(request, f"'{requirement.skill}' is now {requirement.get_type_display()}.")
    return redirect("vacancies:vacancy_detail", pk=pk)


@role_required("HR")
def edit_rubric(request, pk):
    """HR sets how much each part of the match counts. Only while the vacancy is a draft."""
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if vacancy.status != Vacancy.Status.DRAFT:
        messages.error(request, "The rubric is locked after publishing, so every candidate is scored the same way.")
        return redirect("vacancies:vacancy_detail", pk=pk)

    # the saved rubric, or a new one with the default weights
    rubric = Rubric.objects.filter(vacancy=vacancy).first() or Rubric(vacancy=vacancy)

    if request.method == "POST":
        form = RubricForm(request.POST, instance=rubric)
        if form.is_valid():
            rubric = form.save(commit=False)
            rubric.updated_by = request.user
            rubric.save()
            messages.success(request, "Rubric saved.")
            return redirect("vacancies:vacancy_detail", pk=pk)
    else:
        form = RubricForm(instance=rubric)

    return render(request, "vacancies/rubric_form.html", {"vacancy": vacancy, "form": form})

@role_required("HR")
def close_vacancy(request, pk):
    """HR stops new applications. Applications already received can still be screened."""
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if request.method == "POST" and vacancy.status == Vacancy.Status.OPEN:
        vacancy.status = Vacancy.Status.CLOSED
        vacancy.closed_at = timezone.now()
        vacancy.save()
        notify(vacancy.hiring_request.requested_by, f"The vacancy '{vacancy.title}' has been closed to new applications.")
        messages.success(request, "Vacancy closed. It no longer appears on the jobs page, but you can still screen its applications.")
    return redirect("vacancies:vacancy_detail", pk=pk)


@role_required("HR")
def reopen_vacancy(request, pk):
    """HR opens a closed vacancy again, e.g. if not enough people applied."""
    vacancy = get_object_or_404(Vacancy, pk=pk)
    if request.method == "POST" and vacancy.status == Vacancy.Status.CLOSED:
        vacancy.status = Vacancy.Status.OPEN
        vacancy.closed_at = None
        vacancy.save()
        notify(vacancy.hiring_request.requested_by, f"The vacancy '{vacancy.title}' has been reopened for applications.")
        messages.success(request, "Vacancy reopened. Candidates can see it and apply again.")
    return redirect("vacancies:vacancy_detail", pk=pk)