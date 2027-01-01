"""KPBR 2019 & KSDMA 5-Category Suitability Rule Engine.

Produces 0–100 score, overall rating (PASS/WARNING/FAIL), and transparent
item-by-item Pass/Warning/Fail checklist for every SuitabilityRule.
"""
from core.constants import RISK_RANK, ROAD_TYPE_RANK


def _score_slope(slope_deg, max_slope):
    if slope_deg is None:
        return 0.55, "WARNING", f"Slope unavailable (max allowed {max_slope:.1f}°)."
    if slope_deg <= max_slope * 0.65:
        return 1.0, "PASS", f"Gentle slope ({slope_deg:.1f}° ≤ {max_slope:.1f}° limit)."
    if slope_deg <= max_slope:
        return 0.72, "WARNING", f"Moderate slope ({slope_deg:.1f}° approaching {max_slope:.1f}° limit)."
    return 0.2, "FAIL", f"Steep slope ({slope_deg:.1f}° exceeds {max_slope:.1f}° limit)."


def _score_hazard(landslide_risk, flood_risk, max_allowed_landslide):
    ls_rank = RISK_RANK.get(landslide_risk, 0)
    fl_rank = RISK_RANK.get(flood_risk, 0)
    limit_rank = RISK_RANK.get(max_allowed_landslide, 2)

    if landslide_risk == "UNKNOWN" and flood_risk == "UNKNOWN":
        return 0.55, "WARNING", "No active KSDMA hazard layer matched this plot."
    if ls_rank > limit_rank or fl_rank == 3:
        return (
            0.15,
            "FAIL",
            f"High hazard exposure (Landslide: {landslide_risk}, Flood: {flood_risk}).",
        )
    if ls_rank == 2 or fl_rank == 2:
        return (
            0.65,
            "WARNING",
            f"Moderate hazard zone (Landslide: {landslide_risk}, Flood: {flood_risk}).",
        )
    return 1.0, "PASS", f"Low hazard risk (Landslide: {landslide_risk}, Flood: {flood_risk})."


def _score_road(road_type, road_dist_m, allowed_road_types):
    allowed = [r.upper() for r in (allowed_road_types or [])]
    if road_type == "NONE" or road_type is None:
        return 0.25, "WARNING", "Road access data unavailable or no nearby road mapped."
    if road_type in allowed:
        if road_dist_m is not None and road_dist_m <= 150:
            return 1.0, "PASS", f"{road_type.replace('_', ' ').title()} within {road_dist_m:.0f} m."
        if road_dist_m is not None and road_dist_m <= 400:
            return 0.8, "PASS", f"{road_type.replace('_', ' ').title()} at {road_dist_m:.0f} m."
        return 0.65, "WARNING", f"{road_type.replace('_', ' ').title()} is {road_dist_m or 0:.0f} m away."
    min_allowed = min((ROAD_TYPE_RANK.get(r, 1) for r in allowed), default=1)
    if ROAD_TYPE_RANK.get(road_type, 0) >= min_allowed:
        return 0.85, "PASS", f"Better road access available ({road_type.replace('_', ' ').title()})."
    return (
        0.25,
        "FAIL",
        f"Road type {road_type.replace('_', ' ').title()} below required {', '.join(allowed)}.",
    )


def _score_river(river_dist_m, min_river_dist_m):
    if river_dist_m is None:
        return 0.7, "WARNING", f"No mapped river/stream within 2 km (buffer ≥ {min_river_dist_m:.0f} m)."
    if river_dist_m >= min_river_dist_m * 1.5:
        return 1.0, "PASS", f"Safe buffer from stream/river ({river_dist_m:.0f} m ≥ {min_river_dist_m:.0f} m)."
    if river_dist_m >= min_river_dist_m:
        return 0.75, "WARNING", f"Near setback buffer ({river_dist_m:.0f} m vs {min_river_dist_m:.0f} m)."
    return 0.2, "FAIL", f"Too close to waterway ({river_dist_m:.0f} m < {min_river_dist_m:.0f} m setback)."


def _score_utilities(plot, require_water, require_electricity):
    water_ok = plot.water_availability in ("WELL", "PIPE", "BOTH")
    elec_ok = plot.electricity_availability == "AVAILABLE"
    elec_near = plot.electricity_availability == "NEARBY"

    parts = []
    if require_water:
        parts.append(1.0 if water_ok else 0.0)
    else:
        parts.append(1.0 if water_ok else 0.7)

    if require_electricity:
        parts.append(1.0 if elec_ok else (0.6 if elec_near else 0.0))
    else:
        parts.append(1.0 if (elec_ok or elec_near) else 0.7)

    ratio = sum(parts) / len(parts)
    if ratio >= 0.95:
        status = "PASS"
    elif ratio >= 0.5:
        status = "WARNING"
    else:
        status = "FAIL"
    msg = (
        f"Water: {plot.get_water_availability_display()}, "
        f"Electricity: {plot.get_electricity_availability_display()}."
    )
    return ratio, status, msg


def _score_access_town(town_dist_km, category):
    if town_dist_km is None:
        return 0.6, "WARNING", "Town distance unavailable."
    if category in ("COMMERCIAL", "HOSPITAL", "OFFICE"):
        if town_dist_km <= 2.0:
            return 1.0, "PASS", f"Close to town center ({town_dist_km:.2f} km)."
        if town_dist_km <= 5.0:
            return 0.7, "WARNING", f"Moderate distance to town ({town_dist_km:.2f} km)."
        return 0.35, "FAIL", f"Far from urban services ({town_dist_km:.2f} km)."
    # Residential & Agriculture are more tolerant of distance
    if town_dist_km <= 4.0:
        return 1.0, "PASS", f"Convenient town access ({town_dist_km:.2f} km)."
    if town_dist_km <= 8.0:
        return 0.75, "WARNING", f"Rural distance from town ({town_dist_km:.2f} km)."
    return 0.5, "WARNING", f"Remote location ({town_dist_km:.2f} km from town)."


def evaluate_rule_for_analysis(analysis, rule):
    """Evaluate a single SuitabilityRule against PlotGeoAnalysis and return detail dict."""
    plot = analysis.plot
    weights = rule.scoring_weights or {}

    factors = {
        "slope": _score_slope(analysis.slope_deg, rule.max_slope_deg),
        "hazard": _score_hazard(
            analysis.landslide_risk, analysis.flood_risk, rule.max_allowed_landslide_risk
        ),
        "road": _score_road(
            analysis.nearest_road_type, analysis.nearest_road_dist_m, rule.allowed_road_types
        ),
        "river": _score_river(analysis.nearest_river_dist_m, rule.min_river_dist_m),
        "utilities": _score_utilities(plot, rule.require_water, rule.require_electricity),
        "town_access": _score_access_town(analysis.nearest_town_dist_km, rule.category),
    }

    total_score = 0.0
    total_weight = 0.0
    checklist = []
    any_hard_fail = False

    labels = {
        "slope": "Terrain Slope",
        "hazard": "KSDMA Landslide & Flood Hazard",
        "road": "Road Type & Access",
        "river": "River / Stream Setback",
        "utilities": "Water & Electricity",
        "town_access": "Town Accessibility",
    }

    for key, (ratio, status, message) in factors.items():
        w = float(weights.get(key, 0))
        if w <= 0:
            continue
        pts = round(ratio * w, 1)
        total_score += pts
        total_weight += w
        if status == "FAIL" and key in ("hazard", "slope"):
            any_hard_fail = True
        checklist.append(
            {
                "criterion": labels[key],
                "status": status,
                "points": pts,
                "max_points": w,
                "detail": message,
            }
        )

    final_score = round((total_score / total_weight) * 100.0, 1) if total_weight > 0 else 0.0
    if any_hard_fail or final_score < 45.0:
        rating = "FAIL"
    elif final_score < 70.0:
        rating = "WARNING"
    else:
        rating = "PASS"

    return {
        "category": rule.category,
        "label": rule.get_category_display(),
        "reference_guideline": rule.reference_guideline,
        "score": final_score,
        "rating": rating,
        "checklist": checklist,
    }


def evaluate_all_suitability_rules(analysis):
    """Evaluate all SuitabilityRule records, sync PlotSuitabilityResult & cache dict."""
    from core.models import PlotSuitabilityResult, SuitabilityRule

    cached_scores = {}
    for rule in SuitabilityRule.objects.all():
        result = evaluate_rule_for_analysis(analysis, rule)
        PlotSuitabilityResult.objects.update_or_create(
            analysis=analysis,
            rule=rule,
            defaults={"score": result["score"], "rating": result["rating"]},
        )
        cached_scores[rule.category] = {
            "score": result["score"],
            "rating": result["rating"],
            "label": result["label"],
            "reference_guideline": result["reference_guideline"],
            "checklist": result["checklist"],
        }
    return cached_scores
