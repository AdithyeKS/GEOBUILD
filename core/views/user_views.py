"""General User discovery map, filters, plot details, comparison, PDF report, nearest agent, enquiries & reviews."""
import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from urllib.parse import urlencode
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from core.constants import ENTE_BHOOMI_URL, KUTTIKKANAM_CENTER
from core.forms import AgentReviewForm, EnquiryForm
from core.models import (
    AgentProfile,
    AgentReview,
    Enquiry,
    HazardLayer,
    LandPlot,
    SuitabilityRule,
)
from core.services.climate import fetch_live_weather
from core.services.geo_utils import is_within_kuttikkanam
from core.services.legal_demo import check_demo_legal_status
from core.services.ml_clustering import load_ml_metadata
from core.services.nearest_agent import find_verified_agents
from core.services.pdf_report import generate_plot_pdf_bytes
from core.services.suitability import evaluate_rule_for_analysis


def landing_view(request):
    """Flagship public GeoBuild landing page explaining the platform with live MySQL metrics."""
    live_stats = {
        "approved_plots": LandPlot.objects.filter(status="APPROVED").count(),
        "verified_agents": AgentProfile.objects.filter(verification_status="APPROVED").count(),
        "suitability_rules": SuitabilityRule.objects.count(),
        "active_hazards": HazardLayer.objects.filter(is_active=True).count(),
    }
    featured_plots = (
        LandPlot.objects.filter(status="APPROVED")
        .select_related("agent", "geo_analysis")
        .prefetch_related("images")[:3]
    )
    ml_meta = load_ml_metadata()
    return render(
        request,
        "user/landing.html",
        {
            "live_stats": live_stats,
            "featured_plots": featured_plots,
            "ml_meta": ml_meta,
        },
    )


def home_map_view(request):
    """Public Kuttikkanam interactive Leaflet map & multi-criteria filter view."""
    plots_qs = (
        LandPlot.objects.filter(status="APPROVED")
        .select_related("agent", "agent__user", "geo_analysis", "geo_analysis__cluster")
        .prefetch_related("images")
    )

    q = request.GET.get("q", "").strip()
    survey_q = request.GET.get("survey", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    min_area = request.GET.get("min_area", "").strip()
    water = request.GET.get("water", "").strip()
    electricity = request.GET.get("electricity", "").strip()
    category = request.GET.get("category", "RESIDENTIAL").strip().upper()
    min_score = request.GET.get("min_score", "").strip()

    if q:
        plots_qs = plots_qs.filter(Q(title__icontains=q) | Q(description__icontains=q))
    if survey_q:
        plots_qs = plots_qs.filter(
            Q(survey_number__icontains=survey_q) | Q(block_number__icontains=survey_q)
        )
    if max_price:
        try:
            plots_qs = plots_qs.filter(price_per_cent__lte=float(max_price))
        except ValueError:
            pass
    if min_area:
        try:
            plots_qs = plots_qs.filter(area_cents__gte=float(min_area))
        except ValueError:
            pass
    if water:
        if water == "ANY_WATER":
            plots_qs = plots_qs.exclude(water_availability="NONE")
        else:
            plots_qs = plots_qs.filter(water_availability=water)
    if electricity:
        plots_qs = plots_qs.filter(electricity_availability=electricity)

    # List-based filtering for JSON cached suitability score
    min_score_val = None
    if min_score:
        try:
            min_score_val = float(min_score)
        except ValueError:
            min_score_val = None

    plots = []
    map_markers = []
    for p in plots_qs:
        analysis = getattr(p, "geo_analysis", None)
        cat_info = (analysis.suitability_scores or {}).get(category, {}) if analysis else {}
        score = cat_info.get("score")
        if min_score_val is not None and (score is None or float(score) < min_score_val):
            continue
        plots.append({"plot": p, "analysis": analysis, "cat_score": score, "cat_rating": cat_info.get("rating")})
        map_markers.append(
            {
                "id": p.plot_id,
                "title": p.title,
                "lat": float(p.latitude),
                "lng": float(p.longitude),
                "area_cents": float(p.area_cents),
                "price_per_cent": float(p.price_per_cent),
                "total_price": float(p.total_price),
                "survey": f"Blk {p.block_number} / Sy {p.survey_number}",
                "score": score,
                "rating": cat_info.get("rating", "N/A"),
                "landslide": analysis.landslide_risk if analysis else "UNKNOWN",
                "cluster": analysis.cluster.cluster_name if (analysis and analysis.cluster) else "Unclustered",
                "image_url": p.primary_image.image_path.url if p.primary_image else "",
            }
        )

    categories = SuitabilityRule.objects.all().order_by("rule_id")
    ml_meta = load_ml_metadata()
    return render(
        request,
        "user/home.html",
        {
            "plots": plots,
            "map_markers_json": json.dumps(map_markers),
            "categories": categories,
            "selected_category": category,
            "ml_meta": ml_meta,
            "filters": {
                "q": q,
                "survey": survey_q,
                "max_price": max_price,
                "min_area": min_area,
                "water": water,
                "electricity": electricity,
                "category": category,
                "min_score": min_score,
            },
        },
    )


def plot_detail_view(request, plot_id):
    qs = LandPlot.objects.select_related(
        "agent", "agent__user", "geo_analysis", "geo_analysis__cluster"
    ).prefetch_related("images")
    plot = get_object_or_404(qs, pk=plot_id)

    # Non-admin/non-owner can only see APPROVED (or SOLD) plots
    is_owner = request.user.is_authenticated and request.user.role == "AGENT" and getattr(request.user, "agent_profile", None) == plot.agent
    is_admin = request.user.is_authenticated and request.user.is_admin_role
    if plot.status not in ("APPROVED", "SOLD") and not (is_owner or is_admin):
        messages.error(request, "That listing is not publicly available.")
        return redirect("home")

    analysis = getattr(plot, "geo_analysis", None)
    legal = check_demo_legal_status(plot.village, plot.block_number, plot.survey_number)
    live_weather = fetch_live_weather(plot.latitude, plot.longitude)

    rules = list(SuitabilityRule.objects.all().order_by("rule_id"))
    suitability_details = {}
    if analysis:
        for rule in rules:
            suitability_details[rule.category] = evaluate_rule_for_analysis(analysis, rule)

    selected_cat = request.GET.get("category", "RESIDENTIAL").upper()
    if selected_cat not in suitability_details and suitability_details:
        selected_cat = next(iter(suitability_details.keys()))

    enquiry_form = EnquiryForm()
    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.info(request, "Please log in to send a plot enquiry.")
            return redirect(f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}")
        if plot.status != "APPROVED":
            messages.warning(request, "Enquiries are only open for approved listings.")
            return redirect("plot_detail", plot_id=plot.plot_id)
        enquiry_form = EnquiryForm(request.POST)
        if enquiry_form.is_valid():
            enq = enquiry_form.save(commit=False)
            enq.user = request.user
            enq.agent = plot.agent
            enq.plot = plot
            enq.enquiry_type = "BUY_INQUIRY"
            enq.save()
            messages.success(request, "Your buyer enquiry has been sent to the verified agent.")
            return redirect("plot_detail", plot_id=plot.plot_id)

    hazard_checks = analysis.hazard_checks.select_related("layer") if analysis else []
    plain_summary = _build_plain_language_summary(plot, analysis)
    return render(
        request,
        "user/plot_detail.html",
        {
            "plot": plot,
            "analysis": analysis,
            "plain_summary": plain_summary,
            "legal": legal,
            "live_weather": live_weather,
            "suitability_details": suitability_details,
            "suitability_json": json.dumps(suitability_details),
            "selected_cat": selected_cat,
            "rules": rules,
            "enquiry_form": enquiry_form,
            "hazard_checks": hazard_checks,
            "street_view_url": f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={float(plot.latitude):.6f},{float(plot.longitude):.6f}",
        },
    )


def _build_plain_language_summary(plot, analysis):
    """Translate technical GIS/DEM/KSDMA metrics into plain everyday language."""
    items = []
    if analysis:
        # Slope
        slope = analysis.slope_deg
        if slope is None:
            items.append({"label": "Land Slope", "value": "Not measured yet", "note": "Verify on site before building.", "tone": "warning-soft", "icon": "bi-rulers"})
        elif slope <= 8:
            items.append({"label": "Land Slope", "value": f"Very Gentle ({slope:.1f}°)", "note": "Easy & economical to build on.", "tone": "pass", "icon": "bi-check-circle"})
        elif slope <= 14:
            items.append({"label": "Land Slope", "value": f"Moderate Slope ({slope:.1f}°)", "note": "Easy to build with minor leveling.", "tone": "pass", "icon": "bi-check-circle"})
        elif slope <= 20:
            items.append({"label": "Land Slope", "value": f"Hilly Slope ({slope:.1f}°)", "note": "Retaining wall may be needed.", "tone": "warning-soft", "icon": "bi-exclamation-triangle"})
        else:
            items.append({"label": "Land Slope", "value": f"Steep Slope ({slope:.1f}°)", "note": "Better for plantation or specialist design.", "tone": "fail", "icon": "bi-exclamation-octagon"})

        # Landslide
        ls = analysis.landslide_risk
        ls_map = {
            "LOW": ("Low Landslide Risk", "Safe zone (checked against hazard layer).", "pass"),
            "MODERATE": ("Moderate Landslide Risk", "Check slope drainage before construction.", "warning-soft"),
            "HIGH": ("High Landslide Risk", "Caution — consult a geotechnical engineer.", "fail"),
            "UNKNOWN": ("Not Checked Yet", "Upload a KSDMA hazard layer in Admin.", "warning-soft"),
        }
        lv, ln, lt = ls_map.get(ls, ls_map["UNKNOWN"])
        items.append({"label": "Landslide Safety", "value": lv, "note": ln, "tone": lt, "icon": "bi-shield-check"})

        # Flood
        fl = analysis.flood_risk
        fl_map = {
            "LOW": ("Low Flood Risk", "Elevated terrain, low waterlogging risk.", "pass"),
            "MODERATE": ("Moderate Flood Risk", "Verify monsoon drainage & stream level.", "warning-soft"),
            "HIGH": ("High Flood Risk", "Low-lying pocket — avoid ground-floor risk.", "fail"),
            "UNKNOWN": ("Not Checked Yet", "Upload a KSDMA flood layer in Admin.", "warning-soft"),
        }
        fv, fn, ft = fl_map.get(fl, fl_map["UNKNOWN"])
        items.append({"label": "Flood Safety", "value": fv, "note": fn, "tone": ft, "icon": "bi-water"})

        # Road access
        rt = analysis.nearest_road_type
        rd_map = {
            "HIGHWAY": ("Highway Frontage", "Excellent year-round vehicle access.", "pass"),
            "MAIN_ROAD": ("Main Road Access", "Smooth access for cars & commercial vehicles.", "pass"),
            "LOCAL_ROAD": ("Local Road Access", "Check road width for trucks or buses.", "warning-soft"),
            "TRACK": ("Unpaved Track", "Limited vehicle access in monsoon.", "fail"),
            "NONE": ("Road Info Missing", "Confirm approach road with the agent.", "warning-soft"),
        }
        rv, rn, rtone = rd_map.get(rt, rd_map["NONE"])
        items.append({"label": "Road Access", "value": rv, "note": rn, "tone": rtone, "icon": "bi-signpost-split"})

        # Elevation & climate
        elev = analysis.elevation_m
        if elev is not None:
            items.append({
                "label": "Climate & Elevation",
                "value": f"Cool High-Range ({elev:.0f} m)",
                "note": "Pleasant hill weather typical of Kuttikkanam.",
                "tone": "pass",
                "icon": "bi-cloud-sun",
            })

    # Utilities
    has_water = plot.water_availability != "NONE"
    has_elec = plot.electricity_availability == "AVAILABLE"
    elec_near = plot.electricity_availability == "NEARBY"
    items.append({
        "label": "Water & Power",
        "value": f"{plot.get_water_availability_display()} • {plot.get_electricity_availability_display()}",
        "note": "Ready for immediate use." if (has_water and has_elec) else ("Partial utilities available." if (has_water or elec_near or has_elec) else "Confirm utility connections before buying."),
        "tone": "pass" if (has_water and has_elec) else ("warning-soft" if (has_water or elec_near or has_elec) else "fail"),
        "icon": "bi-lightning-charge",
    })
    return items


def plot_pdf_report_view(request, plot_id):
    plot = get_object_or_404(
        LandPlot.objects.select_related("agent", "agent__user", "geo_analysis", "geo_analysis__cluster"),
        pk=plot_id,
    )
    analysis = getattr(plot, "geo_analysis", None)
    legal = check_demo_legal_status(plot.village, plot.block_number, plot.survey_number)
    suitability_list = []
    if analysis:
        for rule in SuitabilityRule.objects.all().order_by("rule_id"):
            suitability_list.append(evaluate_rule_for_analysis(analysis, rule))

    pdf_bytes = generate_plot_pdf_bytes(
        {
            "plot": plot,
            "analysis": analysis,
            "legal": legal,
            "suitability_list": suitability_list,
            "ente_bhoomi_url": ENTE_BHOOMI_URL,
        }
    )
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="GeoBuild_Plot_{plot.plot_id}_Report.pdf"'
    return resp


def compare_plots_view(request):
    approved_plots = LandPlot.objects.filter(status="APPROVED").select_related(
        "geo_analysis", "geo_analysis__cluster"
    )
    raw_ids = request.GET.getlist("ids")
    selected_ids = []
    for rid in raw_ids[:3]:
        try:
            selected_ids.append(int(rid))
        except ValueError:
            pass

    selected_plots = list(approved_plots.filter(plot_id__in=selected_ids)) if selected_ids else []
    rules = list(SuitabilityRule.objects.all().order_by("rule_id"))

    comparison_rows = []
    for p in selected_plots:
        a = getattr(p, "geo_analysis", None)
        scores = {}
        if a:
            for r in rules:
                cached = (a.suitability_scores or {}).get(r.category)
                scores[r.category] = cached or evaluate_rule_for_analysis(a, r)
        comparison_rows.append({"plot": p, "analysis": a, "scores": scores})

    return render(
        request,
        "user/compare.html",
        {
            "approved_plots": approved_plots,
            "selected_ids": selected_ids,
            "comparison_rows": comparison_rows,
            "rules": rules,
        },
    )


def find_agents_view(request):
    """Find nearest verified agents via Haversine + heapq Priority Queue, plus rating sort."""
    sort_by = request.GET.get("sort", "distance")
    raw_lat = request.GET.get("lat", "").strip()
    raw_lng = request.GET.get("lng", "").strip()

    pin_lat = pin_lng = None
    if raw_lat and raw_lng:
        try:
            lat_f, lng_f = float(raw_lat), float(raw_lng)
            if is_within_kuttikkanam(lat_f, lng_f):
                pin_lat, pin_lng = lat_f, lng_f
            else:
                messages.warning(request, "Pinned location must be inside the Kuttikkanam pilot bounds.")
        except ValueError:
            messages.warning(request, "Invalid coordinates provided.")

    agents = find_verified_agents(lat=pin_lat, lng=pin_lng, sort_by=sort_by, top_k=20)
    review_form = AgentReviewForm()
    request_form = EnquiryForm()

    if request.method == "POST":
        if not request.user.is_authenticated:
            messages.info(request, "Please log in to contact an agent or submit a review.")
            return redirect(f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}")

        action = request.POST.get("action")
        agent_id = request.POST.get("agent_id")
        agent_obj = get_object_or_404(AgentProfile, pk=agent_id, verification_status="APPROVED")

        if action == "list_request":
            request_form = EnquiryForm(request.POST)
            if request_form.is_valid():
                enq = request_form.save(commit=False)
                enq.user = request.user
                enq.agent = agent_obj
                enq.plot = None
                enq.enquiry_type = "LIST_LAND_REQUEST"
                enq.save()
                messages.success(request, f"Listing request sent to {agent_obj.display_name}.")
                return redirect("find_agents")
        elif action == "review":
            review_form = AgentReviewForm(request.POST)
            if review_form.is_valid():
                AgentReview.objects.update_or_create(
                    agent=agent_obj,
                    user=request.user,
                    defaults={
                        "rating": review_form.cleaned_data["rating"],
                        "comment": review_form.cleaned_data["comment"],
                    },
                )
                messages.success(request, f"Your review for {agent_obj.display_name} has been saved.")
                return redirect("find_agents")

    user_reviews = {}
    if request.user.is_authenticated:
        for rev in AgentReview.objects.filter(user=request.user):
            user_reviews[rev.agent_id] = rev

    agent_markers = [
        {
            "id": item["agent"].agent_id,
            "name": item["agent"].display_name,
            "area": item["agent"].service_area_name,
            "lat": float(item["agent"].service_lat),
            "lng": float(item["agent"].service_lng),
            "distance_km": item["distance_km"],
            "avg_rating": item["avg_rating"],
        }
        for item in agents
    ]

    return render(
        request,
        "user/find_agents.html",
        {
            "agents": agents,
            "agent_markers_json": json.dumps(agent_markers),
            "pin_lat": pin_lat if pin_lat is not None else KUTTIKKANAM_CENTER[0],
            "pin_lng": pin_lng if pin_lng is not None else KUTTIKKANAM_CENTER[1],
            "has_pin": pin_lat is not None,
            "sort_by": sort_by,
            "request_form": request_form,
            "review_form": review_form,
            "user_reviews": user_reviews,
        },
    )


@login_required
def my_enquiries_view(request):
    enquiries = Enquiry.objects.filter(user=request.user).select_related(
        "agent", "agent__user", "plot"
    ).order_by("-created_at")
    return render(request, "user/my_enquiries.html", {"enquiries": enquiries})
