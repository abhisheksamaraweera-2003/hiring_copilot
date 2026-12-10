from .models import Notification, User


def notify(user, message):
    """Send one notification to one user."""
    Notification.objects.create(user=user, message=message)


def notify_role(role, message):
    """Send the same notification to every active user with this role."""
    for user in User.objects.filter(role=role, is_active=True):
        notify(user, message)
        