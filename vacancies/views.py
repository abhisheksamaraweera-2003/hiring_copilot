from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.decorators import role_required

from .forms import HiringRequestForm
from .models import HiringRequest
from accounts.notifications import notify, notify_role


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
            message = f"Your hiring request '{hiring_request.job_tittle}' was {hiring_request.get_status_display().lower()}."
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