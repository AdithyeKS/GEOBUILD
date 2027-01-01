"""Elevation & DEM-based slope estimation via Open-Meteo Elevation API.

Note: Slope is a preliminary DEM estimate derived from ~60 m central-difference
offset points (N/S/E/W), not a ground-truth engineering survey.
"""
import math
import requests

OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
OFFSET_METERS = 60.0


def fetch_elevation_and_slope(lat, lng, timeout=6):
    """Return dict with elevation_m, slope_deg, source, and status note."""
    lat, lng = float(lat), float(lng)
    dlat = OFFSET_METERS / 111320.0
    dlng = OFFSET_METERS / (111320.0 * max(math.cos(math.radians(lat)), 0.1))

    # Sample order: center, north, south, east, west
    lats = [lat, lat + dlat, lat - dlat, lat, lat]
    lngs = [lng, lng, lng, lng + dlng, lng - dlng]

    try:
        resp = requests.get(
            OPEN_METEO_ELEVATION_URL,
            params={
                "latitude": ",".join(f"{x:.6f}" for x in lats),
                "longitude": ",".join(f"{x:.6f}" for x in lngs),
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        elevations = resp.json().get("elevation", [])
        if len(elevations) != 5 or any(v is None for v in elevations):
            raise ValueError("Incomplete elevation array returned")

        center, north, south, east, west = [float(v) for v in elevations]
        dz_dy = (north - south) / (2.0 * OFFSET_METERS)
        dz_dx = (east - west) / (2.0 * OFFSET_METERS)
        slope_rad = math.atan(math.sqrt(dz_dx ** 2 + dz_dy ** 2))
        slope_deg = round(math.degrees(slope_rad), 2)

        return {
            "elevation_m": round(center, 1),
            "slope_deg": slope_deg,
            "source": "Open-Meteo Elevation API (DEM ~60m central-difference estimate)",
            "ok": True,
        }
    except Exception as exc:
        return {
            "elevation_m": None,
            "slope_deg": None,
            "source": f"Unavailable ({type(exc).__name__})",
            "ok": False,
        }
