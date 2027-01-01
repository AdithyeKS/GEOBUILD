"""Admin Dashboard, Verification Queues, Hazard Layers, Rules, Legal CRUD, and ML Retraining."""
from django.contrib import messages
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from core.decorators import admin_required
from core.forms import (
    AdminReviewActionForm,
    DemoLegalRecordForm,
    HazardLayerForm,
    SuitabilityRuleForm,
)
from core.models import (
    AgentProfile,
    AgentReview,
    DemoLegalRecord,
    Enquiry,
    HazardLayer,
    LandPlot,
    PlotCluster,
    PlotGeoAnalysis,
    SuitabilityRule,
    User,
)
from core.services.ksdma_hazard import evaluate_plot_hazards
from core.services.ml_clustering import load_ml_metadata, train_plot_clusters
from core.services.suitability import evaluate_all_suitability_rules


@admin_required
def admin_dashboard_view(request):
    stats = {
        "total_users": User.objects.count(),
        "total_agents": AgentProfile.objects.count(),
        "pending_agents": AgentProfile.objects.filter(verification_status="PENDING").count(),
        "approved_agents": AgentProfile.objects.filter(verification_status="APPROVED").count(),
        "total_plots": LandPlot.objects.count(),
        "pending_plots": LandPlot.objects.filter(status="PENDING").count(),
        "approved_plots": LandPlot.objects.filter(status="APPROVED").count(),
        "total_enquiries": Enquiry.objects.count(),
        "total_reviews": AgentReview.objects.count(),
        "avg_agent_rating": AgentReview.objects.aggregate(avg=Avg("rating"))["avg"],
    }
    ml_meta = load_ml_metadata()
    clusters = PlotCluster.objects.annotate(plot_count=Count("analyses"))
    pending_agents = AgentProfile.objects.select_related("user").filter(verification_status="PENDING")[:5]
    pending_plots = LandPlot.objects.select_related("agent", "agent__user", "geo_analysis").filter(status="PENDING")[:5]
    return render(
        request,
        "admin_panel/dashboard.html",
        {
            "stats": stats,
            "ml_meta": ml_meta,
            "clusters": clusters,
            "pending_agents": pending_agents,
            "pending_plots": pending_plots,
        },
    )


@admin_required
def admin_users_view(request):
    if request.method == "POST":
        user_id = request.POST.get("user_id")
        target = get_object_or_404(User, pk=user_id)
        if target.pk == request.user.pk:
            messages.warning(request, "You cannot deactivate your own admin account.")
        else:
            target.is_active = not target.is_active
            target.save(update_fields=["is_active"])
            state = "activated" if target.is_active else "deactivated"
            messages.success(request, f"User '{target.username}' {state}.")
        return redirect("admin_users")

    users = User.objects.all().order_by("-date_joined")
    return render(request, "admin_panel/users.html", {"users": users})


@admin_required
def admin_agents_view(request):
    if request.method == "POST":
        agent_id = request.POST.get("agent_id")
        profile = get_object_or_404(AgentProfile, pk=agent_id)
        form = AdminReviewActionForm(request.POST)
        if form.is_valid():
            profile.verification_status = form.cleaned_data["status"]
            profile.admin_remarks = form.cleaned_data["admin_remarks"].strip()
            profile.verified_at = timezone.now() if profile.verification_status == "APPROVED" else None
            profile.save(update_fields=["verification_status", "admin_remarks", "verified_at"])
            messages.success(
                request,
                f"Agent '{profile.display_name}' marked as {profile.get_verification_status_display()}.",
            )
            return redirect("admin_agents")
        messages.error(request, "Invalid verification action.")

    agents = AgentProfile.objects.select_related("user").annotate(
        plot_count=Count("plots", distinct=True),
        avg_rating=Avg("reviews__rating"),
        review_count=Count("reviews", distinct=True),
    ).order_by("verification_status", "agent_id")
    return render(request, "admin_panel/agents.html", {"agents": agents})


@admin_required
def admin_plots_view(request):
    if request.method == "POST":
        plot_id = request.POST.get("plot_id")
        plot = get_object_or_404(LandPlot, pk=plot_id)
        form = AdminReviewActionForm(request.POST)
        if form.is_valid():
            plot.status = form.cleaned_data["status"]
            plot.admin_remarks = form.cleaned_data["admin_remarks"].strip()
            plot.save(update_fields=["status", "admin_remarks"])
            messages.success(request, f"Plot '{plot.title}' marked as {plot.get_status_display()}.")
            return redirect("admin_plots")
        messages.error(request, "Invalid approval action.")

    status_filter = request.GET.get("status", "")
    qs = LandPlot.objects.select_related("agent", "agent__user", "geo_analysis").prefetch_related("images")
    if status_filter:
        qs = qs.filter(status=status_filter)

    plots_with_legal = [{"plot": p, "legal_record": p.demo_legal_record} for p in qs]
    return render(
        request,
        "admin_panel/plots.html",
        {"plots_with_legal": plots_with_legal, "status_filter": status_filter},
    )


@admin_required
def admin_hazard_layers_view(request):
    form = HazardLayerForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        action = request.POST.get("action", "upload")
        if action == "toggle":
            layer = get_object_or_404(HazardLayer, pk=request.POST.get("layer_id"))
            layer.is_active = not layer.is_active
            layer.save(update_fields=["is_active"])
            messages.info(request, f"Layer '{layer.name}' set to {'Active' if layer.is_active else 'Inactive'}.")
            return redirect("admin_hazards")
        if action == "delete":
            layer = get_object_or_404(HazardLayer, pk=request.POST.get("layer_id"))
            layer.delete()
            messages.success(request, "Hazard layer deleted.")
            return redirect("admin_hazards")
        if action == "recheck_all":
            count = 0
            for analysis in PlotGeoAnalysis.objects.select_related("plot"):
                ls, fl = evaluate_plot_hazards(analysis)
                analysis.landslide_risk = ls
                analysis.flood_risk = fl
                analysis.save(update_fields=["landslide_risk", "flood_risk"])
                analysis.suitability_scores = evaluate_all_suitability_rules(analysis)
                analysis.save(update_fields=["suitability_scores"])
                count += 1
            messages.success(request, f"Re-checked hazards & suitability across {count} plots.")
            return redirect("admin_hazards")
        if form.is_valid():
            layer = form.save()
            messages.success(request, f"Uploaded hazard layer '{layer.name}'. Click 'Re-check All Plots' to apply.")
            return redirect("admin_hazards")

    layers = HazardLayer.objects.all()
    return render(request, "admin_panel/hazards.html", {"layers": layers, "form": form})


@admin_required
def admin_suitability_rules_view(request):
    rules = SuitabilityRule.objects.all().order_by("rule_id")
    edit_id = request.GET.get("edit")
    editing_rule = get_object_or_404(SuitabilityRule, pk=edit_id) if edit_id else None
    form = SuitabilityRuleForm(request.POST or None, instance=editing_rule) if editing_rule else None

    if request.method == "POST":
        rule_id = request.POST.get("rule_id")
        if request.POST.get("action") == "recalculate_all":
            count = 0
            for analysis in PlotGeoAnalysis.objects.select_related("plot"):
                analysis.suitability_scores = evaluate_all_suitability_rules(analysis)
                analysis.save(update_fields=["suitability_scores"])
                count += 1
            messages.success(request, f"Re-evaluated suitability rules for {count} plots.")
            return redirect("admin_rules")

        editing_rule = get_object_or_404(SuitabilityRule, pk=rule_id)
        form = SuitabilityRuleForm(request.POST, instance=editing_rule)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated {editing_rule.get_category_display()} rule.")
            return redirect("admin_rules")

    return render(
        request,
        "admin_panel/rules.html",
        {"rules": rules, "editing_rule": editing_rule, "form": form},
    )


@admin_required
def admin_legal_records_view(request):
    edit_id = request.GET.get("edit")
    instance = get_object_or_404(DemoLegalRecord, pk=edit_id) if edit_id else None
    form = DemoLegalRecordForm(request.POST or None, instance=instance)

    if request.method == "POST":
        if request.POST.get("action") == "delete":
            rec = get_object_or_404(DemoLegalRecord, pk=request.POST.get("record_id"))
            rec.delete()
            messages.success(request, "Demo legal record deleted.")
            return redirect("admin_legal")
        rec_id = request.POST.get("record_id")
        if rec_id:
            instance = get_object_or_404(DemoLegalRecord, pk=rec_id)
            form = DemoLegalRecordForm(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Demo legal record saved.")
            return redirect("admin_legal")

    records = DemoLegalRecord.objects.all()
    return render(
        request,
        "admin_panel/legal.html",
        {"records": records, "form": form, "editing": instance},
    )


@admin_required
def admin_retrain_ml_view(request):
    if request.method == "POST":
        try:
            k_val = int(request.POST.get("k", 3))
        except ValueError:
            k_val = 3
        meta = train_plot_clusters(requested_k=k_val)
        if meta["ok"]:
            messages.success(
                request,
                f"K-Means retrained (k={meta['k']}, n={meta['n_samples']}, "
                f"Silhouette Score={meta['silhouette_score']}).",
            )
        else:
            messages.warning(request, meta["message"])
    return redirect("admin_dashboard")


@admin_required
def admin_enquiries_reviews_view(request):
    enquiries = Enquiry.objects.select_related("user", "agent", "agent__user", "plot").all()[:100]
    reviews = AgentReview.objects.select_related("user", "agent", "agent__user").all()[:100]
    return render(
        request,
        "admin_panel/enquiries_reviews.html",
        {"enquiries": enquiries, "reviews": reviews},
    )
