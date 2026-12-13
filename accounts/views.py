from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect

from .forms import CandidateSignUpForm

@login_required
def home(request):
    return render(request, "accounts/home.html")

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .decorators import role_required


@login_required
def home(request):
    return render(request, "accounts/home.html")


@role_required("HR")
def hr_test(request):
    return render(request, "accounts/hr_test.html")

@login_required
def notification_list(request):
    notifications = list(request.user.notifications.all()[:50])
    request.user.notifications.filter(is_read=False).update(is_read=True)
    return render(request, "accounts/notifications.html", {"notifications": notifications})

def register(request):
    """Public sign-up page for candidates."""
    if request.user.is_authenticated:
        return redirect("home")  # already logged in: no need to register

    if request.method == "POST":
        form = CandidateSignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)  # log the new candidate straight in
            messages.success(request, f"Welcome, {user.first_name or user.username}! Your account was created.")
            return redirect("home")
    else:
        form = CandidateSignUpForm()

    return render(request, "accounts/register.html", {"form": form})