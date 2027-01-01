"""Live JSON API endpoints for interactive map inspection & on-demand OSRM road routing."""
from django.core.cache import cache
from django.http import JsonResponse
from core.services.climate import fetch_live_weather
from core.services.elevation import fetch_elevation_and_slope
from core.services.geo_utils import infer_kuttikkanam_soil, is_within_kuttikkanam
from core.services.osm_osrm import (
    fetch_live_nearby_pois,
    fetch_nearest_town_distance,
    fetch_osrm_route_geometry,
)


def api_location_insights(request):
    """Return real elevation, slope, soil, live weather, nearest town & categorized POIs.

    Results are cached for 10 minutes per ~100 m cell so repeat clicks & the
    navbar telemetry pill load instantaneously with zero lag.
    """
    try:
        lat = float(request.GET.get("lat", ""))
        lng = float(request.GET.get("lng", ""))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "Invalid latitude or longitude."}, status=400)

    if not is_within_kuttikkanam(lat, lng):
        return JsonResponse(
            {"ok": False, "error": "Selected location must be inside the Kuttikkanam pilot area."},
            status=400,
        )

    cache_key = f"loc_insights_v1_{round(lat, 3)}_{round(lng, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return JsonResponse(cached)

    elev = fetch_elevation_and_slope(lat, lng, timeout=5)
    weather = fetch_live_weather(lat, lng, timeout=4)
    soil = infer_kuttikkanam_soil(
        lat, lng, elevation_m=elev.get("elevation_m"), slope_deg=elev.get("slope_deg")
    )
    pois = fetch_live_nearby_pois(lat, lng, radius_m=8000, timeout=8)
    town = fetch_nearest_town_distance(lat, lng, timeout=4)

    payload = {
        "ok": True,
        "lat": round(lat, 6),
        "lng": round(lng, 6),
        "elevation_m": elev.get("elevation_m"),
        "slope_deg": elev.get("slope_deg"),
        "soil_type": soil,
        "weather": weather,
        "town": town,
        "pois_ok": pois["ok"],
        "pois": pois["groups"],
        "street_view_url": f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lng:.6f}",
        "google_maps_url": f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lng:.6f}",
    }
    cache.set(cache_key, payload, timeout=600)
    return JsonResponse(payload)


def api_route(request):
    """Return exact OSRM road route polyline geometry, distance (km), and ETA (min)."""
    try:
        lat1 = float(request.GET.get("from_lat", ""))
        lng1 = float(request.GET.get("from_lng", ""))
        lat2 = float(request.GET.get("to_lat", ""))
        lng2 = float(request.GET.get("to_lng", ""))
    except (TypeError, ValueError):
        return JsonResponse({"ok": False, "error": "Invalid route coordinates."}, status=400)

    route = fetch_osrm_route_geometry(lat1, lng1, lat2, lng2, timeout=6)
    return JsonResponse(route)
