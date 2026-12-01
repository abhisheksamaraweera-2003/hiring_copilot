from django.contrib.auth.decorators import login_required
from django.shortcuts import render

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