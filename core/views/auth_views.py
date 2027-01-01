"""Authentication, Registration, Profile, and Protected ID Proof views."""
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from core.forms import (
    AgentRegistrationForm,
    GeoBuildLoginForm,
    UserProfileForm,
    UserRegistrationForm,
)
from core.models import AgentProfile


def login_view(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)
    form = GeoBuildLoginForm(request, data=request.POST or None)
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        login(request, user)
        messages.success(request, f"Welcome back, {user.first_name or user.username}!")
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(next_url)
        return _redirect_by_role(user)
    return render(request, "auth/login.html", {"form": form, "next": next_url})


def _redirect_by_role(user):
    if user.is_admin_role:
        return redirect("admin_dashboard")
    if user.role == "AGENT":
        return redirect("agent_dashboard")
    return redirect("home")


@login_required
def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("home")


def register_user_view(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)
    form = UserRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Account created! Explore verified plots in Kuttikkanam.")
        return redirect("home")
    return render(request, "auth/register_user.html", {"form": form})


def register_agent_view(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)
    form = AgentRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            user = form.save(commit=False)
            user.role = "AGENT"
            user.email = form.cleaned_data["email"].lower().strip()
            user.save()
            profile = AgentProfile.objects.create(
                user=user,
                agency_name=form.cleaned_data.get("agency_name") or None,
                service_area_name=form.cleaned_data.get("service_area_name") or "Kuttikkanam",
                service_lat=form.cleaned_data["service_lat"],
                service_lng=form.cleaned_data["service_lng"],
                id_proof=form.cleaned_data["id_proof"],
                verification_status="PENDING",
            )
        login(request, user)
        return render(request, "auth/agent_application_submitted.html", {"agent": profile})
    return render(request, "auth/register_agent.html", {"form": form})


@login_required
def edit_profile_view(request):
    form = UserProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile updated successfully.")
        return redirect("edit_profile")
    return render(request, "auth/profile.html", {"form": form})


@login_required
def protected_id_proof_view(request, agent_id):
    """Serve agent ID proof only to Admins or the owning Agent."""
    profile = get_object_or_404(AgentProfile, pk=agent_id)
    is_owner = request.user.pk == profile.user_id
    if not (request.user.is_admin_role or is_owner):
        return HttpResponseForbidden("You are not authorized to view this ID proof.")
    if not profile.id_proof:
        raise Http404("No ID proof uploaded.")
    try:
        return FileResponse(profile.id_proof.open("rb"), as_attachment=False)
    except FileNotFoundError:
        raise Http404("ID proof file missing on disk.")
