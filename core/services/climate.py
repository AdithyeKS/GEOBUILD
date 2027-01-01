"""Open-Meteo Archive (1-year summary) & Live Weather Forecast services."""
from datetime import date, timedelta
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


def fetch_annual_climate_summary(lat, lng, timeout=8):
    """Fetch past 1 year daily max/min temperature and precipitation from ERA5."""
    end_date = date.today() - timedelta(days=2)
    start_date = end_date - timedelta(days=364)

    try:
        resp = requests.get(
            ARCHIVE_URL,
            params={
                "latitude": f"{float(lat):.6f}",
                "longitude": f"{float(lng):.6f}",
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "timezone": "Asia/Kolkata",
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        tmax = [v for v in daily.get("temperature_2m_max", []) if v is not None]
        tmin = [v for v in daily.get("temperature_2m_min", []) if v is not None]
        precip = [v for v in daily.get("precipitation_sum", []) if v is not None]

        annual_rain = round(sum(precip), 1) if precip else None
        rainy_days = sum(1 for v in precip if v >= 1.0)
        summary = {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "avg_max_temp_c": round(sum(tmax) / len(tmax), 1) if tmax else None,
            "avg_min_temp_c": round(sum(tmin) / len(tmin), 1) if tmin else None,
            "annual_rainfall_mm": annual_rain,
            "rainy_days": rainy_days,
            "source": "Open-Meteo ERA5 Archive",
            "ok": True,
        }
        return annual_rain, summary
    except Exception as exc:
        return None, {
            "period_start": start_date.isoformat(),
            "period_end": end_date.isoformat(),
            "avg_max_temp_c": None,
            "avg_min_temp_c": None,
            "annual_rainfall_mm": None,
            "rainy_days": None,
            "source": f"Unavailable ({type(exc).__name__})",
            "ok": False,
        }


def fetch_live_weather(lat, lng, timeout=5):
    """Fetch live weather for the Plot Detail page with safe fallback."""
    try:
        resp = requests.get(
            FORECAST_URL,
            params={
                "latitude": f"{float(lat):.6f}",
                "longitude": f"{float(lng):.6f}",
                "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code,precipitation",
                "timezone": "Asia/Kolkata",
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        current = resp.json().get("current", {})
        code = current.get("weather_code")
        return {
            "ok": True,
            "temperature_c": current.get("temperature_2m"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "wind_kmh": current.get("wind_speed_10m"),
            "precipitation_mm": current.get("precipitation"),
            "condition": WMO_WEATHER_CODES.get(code, "Weather data available"),
            "observed_at": current.get("time"),
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Live weather temporarily unavailable ({type(exc).__name__}).",
        }
