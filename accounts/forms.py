from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User

class CandidateSignUpForm (UserCreationForm):
    """Sign-up form for candidates. Staff accounts are never created here."""

    email = forms.EmailField(required=True) #make email reequired (it's optioal by default)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email") #password fiuelds come from UserCreationForm

    def clean_email(self):
        """Stop two accounts using the same email address."""
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def save(self, commit=True):
        """Save the new user, always as a candidate."""
        user = super().save(commit=False) #build the user (with the hashed password) but don't save yet
        user.role = User.Role.CANDIDATE #the role is set here, never choosen by the person signing up
        if commit:
            user.save()
        return user