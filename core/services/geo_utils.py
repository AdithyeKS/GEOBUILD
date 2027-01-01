"""Shared geospatial utilities: Haversine formula, bounds checks, soil lookup."""
import math
from core.constants import (
    KUTTIKKANAM_MAX_LAT,
    KUTTIKKANAM_MAX_LNG,
    KUTTIKKANAM_MIN_LAT,
    KUTTIKKANAM_MIN_LNG,
    SOIL_ZONE_LOOKUP,
)

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lng1, lat2, lng2):
    """Return great-circle distance in kilometers between two WGS84 coordinates."""
    lat1, lng1, lat2, lng2 = map(float, (lat1, lng1, lat2, lng2))
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def haversine_m(lat1, lng1, lat2, lng2):
    return haversine_km(lat1, lng1, lat2, lng2) * 1000.0


def is_within_kuttikkanam(lat, lng):
    lat, lng = float(lat), float(lng)
    return (
        KUTTIKKANAM_MIN_LAT <= lat <= KUTTIKKANAM_MAX_LAT
        and KUTTIKKANAM_MIN_LNG <= lng <= KUTTIKKANAM_MAX_LNG
    )


def infer_kuttikkanam_soil(lat, lng, elevation_m=None, slope_deg=None, override=None):
    """Return local Kuttikkanam zone-based soil type, respecting agent override."""
    if override and override.strip():
        return override.strip()[:100]
    if slope_deg is not None and slope_deg >= 20:
        return SOIL_ZONE_LOOKUP["slope"]
    if elevation_m is not None and elevation_m >= 1120:
        return SOIL_ZONE_LOOKUP["ridge"]
    if elevation_m is not None and elevation_m <= 960:
        return SOIL_ZONE_LOOKUP["valley"]
    # Near Kuttikkanam town center
    if haversine_km(lat, lng, 9.5831, 76.9718) <= 0.8:
        return SOIL_ZONE_LOOKUP["town"]
    return SOIL_ZONE_LOOKUP["plantation"]
