"""Orchestrates the automated GeoBuild plot analysis pipeline on submission."""
from core.models import PlotGeoAnalysis
from core.services.climate import fetch_annual_climate_summary
from core.services.elevation import fetch_elevation_and_slope
from core.services.geo_utils import infer_kuttikkanam_soil
from core.services.ksdma_hazard import evaluate_plot_hazards
from core.services.legal_demo import check_demo_legal_status
from core.services.osm_osrm import fetch_osm_and_osrm_context
from core.services.suitability import evaluate_all_suitability_rules


def run_plot_analysis_pipeline(plot, soil_override=None, skip_external=False):
    """Execute full automated geo, climate, hazard, legal, and suitability pipeline.

    Returns dict summarizing analysis results and any external API fallback notes.
    """
    notes = []
    legal = check_demo_legal_status(plot.village, plot.block_number, plot.survey_number)

    if skip_external:
        elev_info = {"elevation_m": 1050.0, "slope_deg": 8.0, "ok": False}
        annual_rain, climate_summary = 2900.0, {"source": "Skipped external fetch", "ok": False}
        osm_info = {
            "ok": False,
            "note": "Skipped external fetch.",
            "nearest_road_type": "LOCAL_ROAD",
            "nearest_road_dist_m": 120.0,
            "nearest_river_dist_m": 300.0,
            "nearest_town_dist_km": 2.0,
            "nearby_facilities": [],
        }
    else:
        elev_info = fetch_elevation_and_slope(plot.latitude, plot.longitude)
        if not elev_info["ok"]:
            notes.append(f"Elevation/Slope: {elev_info['source']}")

        annual_rain, climate_summary = fetch_annual_climate_summary(plot.latitude, plot.longitude)
        if not climate_summary.get("ok"):
            notes.append(f"Climate Archive: {climate_summary.get('source')}")

        osm_info = fetch_osm_and_osrm_context(plot.latitude, plot.longitude)
        if osm_info.get("note"):
            notes.append(osm_info["note"])

    soil_type = infer_kuttikkanam_soil(
        plot.latitude,
        plot.longitude,
        elevation_m=elev_info.get("elevation_m"),
        slope_deg=elev_info.get("slope_deg"),
        override=soil_override,
    )

    analysis, _ = PlotGeoAnalysis.objects.update_or_create(
        plot=plot,
        defaults={
            "elevation_m": elev_info.get("elevation_m"),
            "slope_deg": elev_info.get("slope_deg"),
            "annual_rainfall_mm": annual_rain,
            "nearest_road_type": osm_info["nearest_road_type"],
            "nearest_road_dist_m": osm_info["nearest_road_dist_m"],
            "nearest_river_dist_m": osm_info["nearest_river_dist_m"],
            "nearest_town_dist_km": osm_info["nearest_town_dist_km"],
            "soil_type": soil_type,
            "climate_summary": climate_summary,
            "nearby_facilities": osm_info["nearby_facilities"],
        },
    )

    landslide_risk, flood_risk = evaluate_plot_hazards(analysis)
    analysis.landslide_risk = landslide_risk
    analysis.flood_risk = flood_risk
    analysis.save(update_fields=["landslide_risk", "flood_risk"])

    cached_scores = evaluate_all_suitability_rules(analysis)
    analysis.suitability_scores = cached_scores
    analysis.save(update_fields=["suitability_scores"])

    return {"analysis": analysis, "legal": legal, "notes": notes}
