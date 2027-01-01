"""Role-based access control decorators and ownership checks."""
from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def admin_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_admin_role:
            messages.error(request, "Admin access is required to view that page.")
            return redirect("home")
        return view_func(request, *args, **kwargs)

    return _wrapped


def agent_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if request.user.role != "AGENT" or not hasattr(request.user, "agent_profile"):
            messages.error(request, "An Agent account is required to access that page.")
            return redirect("home")
        return view_func(request, *args, **kwargs)

    return _wrapped


def verified_agent_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if request.user.role != "AGENT" or not hasattr(request.user, "agent_profile"):
            messages.error(
                request,
                "Only Admin-verified real estate agents can submit or manage land plots.",
            )
            return redirect("home")
        if request.user.agent_profile.verification_status != "APPROVED":
            messages.warning(
                request,
                f"Your agent account status is '{request.user.agent_profile.get_verification_status_display()}'. "
                "Only approved agents can submit land listings.",
            )
            return redirect("agent_dashboard")
        return view_func(request, *args, **kwargs)

    return _wrapped


def user_required(view_func):
    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if request.user.role not in ("USER", "ADMIN", "AGENT"):
            messages.error(request, "Please sign in to continue.")
            return redirect("login")
        return view_func(request, *args, **kwargs)

    return _wrapped
