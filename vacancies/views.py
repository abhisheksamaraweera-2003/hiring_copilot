from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required

from .forms import HiringRequestForm, VacancyForm
from .models import HiringRequest, Vacancy
from accounts.notifications import notify, notify_role
from .jd_reader import JDReadError, extract_text
from .ai_service import extract_skills
from .models import HiringRequest, Requirement, Vacancy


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
                f"Hiring request resubmitted: {hiring_request.job_tittle} from {request.user.username}.",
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