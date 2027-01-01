"""Agent Dashboard, Plot Submission Pipeline, Ownership-Checked CRUD, and Enquiry Inbox."""
from django.contrib import messages
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from core.decorators import agent_required, verified_agent_required
from core.forms import (
    AgentProfileUpdateForm,
    EnquiryReplyForm,
    LandPlotForm,
)
from core.models import Enquiry, LandPlot, PlotImage
from core.services.pipeline import run_plot_analysis_pipeline
from core.validators import validate_plot_image_file


@agent_required
def agent_dashboard_view(request):
    agent = request.user.agent_profile
    plots = agent.plots.select_related("geo_analysis").prefetch_related("images")
    enquiries = agent.received_enquiries.select_related("user", "plot")
    rating_stats = agent.reviews.aggregate(avg=Avg("rating"), count=Count("review_id"))
    stats = {
        "total_plots": plots.count(),
        "approved_plots": plots.filter(status="APPROVED").count(),
        "pending_plots": plots.filter(status="PENDING").count(),
        "sold_plots": plots.filter(status="SOLD").count(),
        "open_enquiries": enquiries.filter(reply__isnull=True).count() + enquiries.filter(reply="").count(),
        "avg_rating": round(float(rating_stats["avg"]), 2) if rating_stats["avg"] else None,
        "review_count": rating_stats["count"],
    }
    return render(
        request,
        "agent/dashboard.html",
        {"agent": agent, "plots": plots, "enquiries": enquiries[:8], "stats": stats},
    )


@agent_required
def agent_resubmit_profile_view(request):
    agent = request.user.agent_profile
    form = AgentProfileUpdateForm(
        request.POST or None, request.FILES or None, instance=agent
    )
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        if updated.verification_status in ("CORRECTION", "REJECTED"):
            updated.verification_status = "PENDING"
            updated.admin_remarks = ""
        updated.save()
        messages.success(request, "Agent profile updated and submitted for verification review.")
        return redirect("agent_dashboard")
    return render(request, "agent/edit_profile.html", {"form": form, "agent": agent})


@verified_agent_required
def agent_add_plot_view(request):
    agent = request.user.agent_profile
    form = LandPlotForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        plot = form.save(commit=False)
        plot.agent = agent
        plot.status = "PENDING"
        plot.save()

        # Save multiple uploaded plot images with validation
        uploaded_images = request.FILES.getlist("plot_images")
        saved_count = 0
        for idx, img_file in enumerate(uploaded_images[:8]):
            try:
                validate_plot_image_file(img_file)
                PlotImage.objects.create(
                    plot=plot,
                    image_path=img_file,
                    is_primary=(idx == 0),
                )
                saved_count += 1
            except Exception as exc:
                messages.warning(request, f"Skipped image '{img_file.name}': {exc}")

        # Run full automated pipeline (Legal Demo, Elevation/Slope, Climate, OSM/OSRM, Soil, Hazard, Suitability)
        soil_override = form.cleaned_data.get("soil_type_override")
        result = run_plot_analysis_pipeline(plot, soil_override=soil_override)
        for note in result["notes"]:
            messages.warning(request, f"Fallback note — {note}")

        messages.success(
            request,
            f"Plot '{plot.title}' submitted for Admin approval with {saved_count} photo(s). "
            f"Automated analysis completed (Demo Legal: {result['legal']['label']}).",
        )
        return redirect("agent_dashboard")

    return render(request, "agent/plot_form.html", {"form": form, "mode": "add"})


@verified_agent_required
def agent_edit_plot_view(request, plot_id):
    agent = request.user.agent_profile
    # Object-level ownership enforcement
    plot = get_object_or_404(LandPlot, pk=plot_id, agent=agent)
    current_soil = getattr(getattr(plot, "geo_analysis", None), "soil_type", "")
    form = LandPlotForm(
        request.POST or None,
        request.FILES or None,
        instance=plot,
        initial={"soil_type_override": current_soil},
    )
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        if updated.status in ("CORRECTION", "REJECTED"):
            updated.status = "PENDING"
            updated.admin_remarks = ""
        updated.save()

        uploaded_images = request.FILES.getlist("plot_images")
        has_primary = updated.images.filter(is_primary=True).exists()
        for idx, img_file in enumerate(uploaded_images[:8]):
            try:
                validate_plot_image_file(img_file)
                PlotImage.objects.create(
                    plot=updated,
                    image_path=img_file,
                    is_primary=(not has_primary and idx == 0),
                )
            except Exception as exc:
                messages.warning(request, f"Skipped image '{img_file.name}': {exc}")

        if request.POST.get("rerun_analysis") == "1":
            result = run_plot_analysis_pipeline(
                updated, soil_override=form.cleaned_data.get("soil_type_override")
            )
            for note in result["notes"]:
                messages.warning(request, f"Fallback note — {note}")
            messages.info(request, "Geo, hazard, and suitability analysis re-run successfully.")

        messages.success(request, f"Plot '{updated.title}' updated.")
        return redirect("agent_dashboard")

    return render(request, "agent/plot_form.html", {"form": form, "plot": plot, "mode": "edit"})


@verified_agent_required
def agent_toggle_plot_status_view(request, plot_id):
    if request.method != "POST":
        return redirect("agent_dashboard")
    agent = request.user.agent_profile
    plot = get_object_or_404(LandPlot, pk=plot_id, agent=agent)
    new_status = request.POST.get("status", "")
    allowed = {"SOLD", "UNAVAILABLE", "APPROVED"}
    if new_status in allowed and plot.status in ("APPROVED", "SOLD", "UNAVAILABLE"):
        plot.status = new_status
        plot.save(update_fields=["status"])
        messages.success(request, f"Plot status updated to {plot.get_status_display()}.")
    else:
        messages.warning(request, "That status change is not permitted for the current plot state.")
    return redirect("agent_dashboard")


@verified_agent_required
def agent_rerun_plot_analysis_view(request, plot_id):
    if request.method != "POST":
        return redirect("agent_dashboard")
    agent = request.user.agent_profile
    plot = get_object_or_404(LandPlot, pk=plot_id, agent=agent)
    result = run_plot_analysis_pipeline(plot)
    for note in result["notes"]:
        messages.warning(request, f"Fallback note — {note}")
    messages.success(request, f"Re-analyzed '{plot.title}' successfully.")
    return redirect("agent_dashboard")


@agent_required
def agent_enquiries_view(request):
    agent = request.user.agent_profile
    enquiries = list(
        agent.received_enquiries.select_related("user", "plot").order_by("-created_at")
    )
    if request.method == "POST":
        enq_id = request.POST.get("enquiry_id")
        enquiry = get_object_or_404(Enquiry, pk=enq_id, agent=agent)
        form = EnquiryReplyForm(request.POST, instance=enquiry)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.replied_at = timezone.now()
            obj.save(update_fields=["reply", "replied_at"])
            messages.success(request, "Reply sent successfully.")
            return redirect("agent_enquiries")
        messages.error(request, "Please enter a valid reply message.")

    return render(
        request,
        "agent/enquiries.html",
        {"enquiries": enquiries, "agent": agent},
    )
