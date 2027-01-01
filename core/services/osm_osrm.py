"""Combined OpenStreetMap Overpass API + OSRM driving route service (including GeoJSON polylines)."""
import requests
from django.core.cache import cache
from core.constants import REFERENCE_TOWNS, ROAD_TYPE_RANK
from core.services.geo_utils import haversine_km, haversine_m

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_MIRROR_URL = "https://overpass.kumi.systems/api/interpreter"
OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving"


def _classify_highway(highway_tag):
    tag = (highway_tag or "").lower()
    if tag in ("trunk", "motorway", "primary", "trunk_link", "primary_link"):
        return "HIGHWAY"
    if tag in ("secondary", "tertiary", "secondary_link", "tertiary_link"):
        return "MAIN_ROAD"
    if tag in ("residential", "unclassified", "service", "living_street"):
        return "LOCAL_ROAD"
    if tag in ("track", "path", "footway"):
        return "TRACK"
    return "LOCAL_ROAD" if tag else "NONE"


def _element_coords(elem):
    if "lat" in elem and "lon" in elem:
        return float(elem["lat"]), float(elem["lon"])
    center = elem.get("center")
    if center and "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None, None


def _post_overpass(query, timeout=8):
    """Query primary Overpass API with one mirror fallback for reliability."""
    headers = {"User-Agent": "GeoBuild-Kuttikkanam/1.0 (academic land analysis app)"}
    for url in (OVERPASS_URL, OVERPASS_MIRROR_URL):
        try:
            resp = requests.post(url, data={"data": query}, headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp.json().get("elements", []), True
        except Exception:
            continue
    return [], False


def fetch_osrm_driving_km(lat1, lng1, lat2, lng2, timeout=5):
    """Query OSRM public API for shortest road driving distance (km)."""
    url = f"{OSRM_ROUTE_URL}/{float(lng1):.6f},{float(lat1):.6f};{float(lng2):.6f},{float(lat2):.6f}"
    try:
        resp = requests.get(url, params={"overview": "false"}, timeout=timeout)
        resp.raise_for_status()
        routes = resp.json().get("routes", [])
        if routes and routes[0].get("distance") is not None:
            return round(float(routes[0]["distance"]) / 1000.0, 2)
    except Exception:
        pass
    return None


def fetch_osrm_route_geometry(lat1, lng1, lat2, lng2, timeout=6):
    """Return full road route polyline ([[lat, lng], ...]), distance_km, duration_min.

    Results are cached briefly so clicking back and forth between facilities is instant.
    """
    cache_key = f"osrm_geom_{round(float(lat1), 4)}_{round(float(lng1), 4)}_{round(float(lat2), 4)}_{round(float(lng2), 4)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    straight_km = round(haversine_km(lat1, lng1, lat2, lng2), 2)
    url = f"{OSRM_ROUTE_URL}/{float(lng1):.6f},{float(lat1):.6f};{float(lng2):.6f},{float(lat2):.6f}"
    try:
        resp = requests.get(
            url,
            params={"overview": "full", "geometries": "geojson"},
            timeout=timeout,
        )
        resp.raise_for_status()
        routes = resp.json().get("routes", [])
        if routes:
            rt = routes[0]
            # OSRM GeoJSON uses [lon, lat]; Leaflet polylines expect [lat, lon]
            coords = [[c[1], c[0]] for c in rt["geometry"]["coordinates"]]
            result = {
                "ok": True,
                "mode": "road",
                "coordinates": coords,
                "distance_km": round(float(rt["distance"]) / 1000.0, 2),
                "duration_min": max(1, round(float(rt["duration"]) / 60.0)),
                "straight_km": straight_km,
            }
            cache.set(cache_key, result, timeout=600)
            return result
    except Exception:
        pass

    # Graceful fallback straight-line guide if OSRM server is temporarily unreachable
    fallback = {
        "ok": True,
        "mode": "straight",
        "coordinates": [[float(lat1), float(lng1)], [float(lat2), float(lng2)]],
        "distance_km": straight_km,
        "duration_min": max(1, round(straight_km * 3.0)),
        "straight_km": straight_km,
    }
    return fallback


def fetch_nearest_town_distance(lat, lng, timeout=5):
    """Find nearest reference town (Kuttikkanam / Peermade) with OSRM driving fallback."""
    best_name, best_lat, best_lng, best_air = None, None, None, float("inf")
    for name, tlat, tlng in REFERENCE_TOWNS:
        dist = haversine_km(lat, lng, tlat, tlng)
        if dist < best_air:
            best_name, best_lat, best_lng, best_air = name, tlat, tlng, dist

    driving_km = fetch_osrm_driving_km(lat, lng, best_lat, best_lng, timeout=timeout)
    return {
        "town_name": best_name,
        "lat": best_lat,
        "lng": best_lng,
        "straight_km": round(best_air, 2),
        "driving_km": driving_km,
        "effective_km": driving_km if driving_km is not None else round(best_air, 2),
    }


def _classify_poi_group(tags):
    amenity = (tags.get("amenity") or "").lower()
    shop = (tags.get("shop") or "").lower()
    highway = (tags.get("highway") or "").lower()
    pub_t = (tags.get("public_transport") or "").lower()

    if amenity in ("hospital", "clinic", "pharmacy"):
        return "hospital", amenity.replace("_", " ").title()
    if amenity in ("school", "college", "university"):
        return "school", amenity.replace("_", " ").title()
    if amenity == "marketplace" or shop in (
        "supermarket",
        "convenience",
        "department_store",
        "mall",
        "general",
        "bakery",
    ):
        label = (amenity if amenity == "marketplace" else shop) or "shop"
        return "market", label.replace("_", " ").title()
    if (
        amenity in ("bus_station", "bank", "atm", "fuel")
        or highway == "bus_stop"
        or pub_t in ("platform", "station", "stop_position")
    ):
        raw = amenity or highway or pub_t
        return "transit", raw.replace("_", " ").title()
    return "other", ""


def fetch_live_nearby_pois(lat, lng, radius_m=8000, timeout=8):
    """Fetch real nearby Hospitals, Schools, Markets & Shops, and Transit & Essentials."""
    lat, lng = float(lat), float(lng)
    cache_key = f"pois_v2_{round(lat, 3)}_{round(lng, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    query = f"""
    [out:json][timeout:10];
    (
      node["amenity"~"hospital|clinic|pharmacy|school|college|university|marketplace|bus_station|bank|atm|fuel"](around:{radius_m},{lat},{lng});
      way["amenity"~"hospital|clinic|pharmacy|school|college|university|marketplace|bus_station|bank|atm|fuel"](around:{radius_m},{lat},{lng});
      node["shop"~"supermarket|convenience|mall|department_store|general|bakery"](around:6000,{lat},{lng});
      node["highway"="bus_stop"](around:4000,{lat},{lng});
      node["public_transport"~"platform|station"](around:4000,{lat},{lng});
    );
    out center 150;
    """
    elements, ok = _post_overpass(query, timeout=timeout)
    grouped = {"hospital": [], "school": [], "market": [], "transit": []}
    seen = set()

    for elem in elements:
        tags = elem.get("tags", {})
        elat, elng = _element_coords(elem)
        if elat is None:
            continue
        grp, cat_label = _classify_poi_group(tags)
        if grp not in grouped:
            continue
        name = tags.get("name") or cat_label
        key = (grp, name.lower(), round(elat, 4), round(elng, 4))
        if key in seen:
            continue
        seen.add(key)
        dist_km = round(haversine_km(lat, lng, elat, elng), 2)
        grouped[grp].append(
            {
                "name": name,
                "category": cat_label,
                "group": grp,
                "lat": round(elat, 6),
                "lng": round(elng, 6),
                "straight_km": dist_km,
            }
        )

    for grp in grouped:
        if grp == "hospital":
            grouped[grp].sort(
                key=lambda p: (
                    0 if p["category"].lower() == "hospital" else (1 if p["category"].lower() == "clinic" else 2),
                    p["straight_km"],
                )
            )
        else:
            grouped[grp].sort(key=lambda p: p["straight_km"])
        grouped[grp] = grouped[grp][:6]

    payload = {"ok": ok, "groups": grouped}
    if ok:
        cache.set(cache_key, payload, timeout=600)
    return payload


def fetch_osm_and_osrm_context(lat, lng, timeout=8):
    """Single combined Overpass query for roads, rivers, and POIs, enriched with OSRM."""
    lat, lng = float(lat), float(lng)
    town_info = fetch_nearest_town_distance(lat, lng, timeout=min(timeout, 5))

    query = f"""
    [out:json][timeout:12];
    (
      way["highway"](around:1500,{lat},{lng});
      way["waterway"~"river|stream|canal"](around:2000,{lat},{lng});
      node["amenity"~"hospital|clinic|school|college|marketplace|pharmacy"](around:6000,{lat},{lng});
      way["amenity"~"hospital|clinic|school|college|marketplace|pharmacy"](around:6000,{lat},{lng});
      node["shop"~"supermarket|convenience"](around:4000,{lat},{lng});
    );
    out center 120;
    """

    best_road_type = "NONE"
    best_road_dist = None
    best_river_dist = None
    facilities = []
    elements, ok = _post_overpass(query, timeout=timeout)
    note = ""

    if ok:
        poi_candidates = []
        for elem in elements:
            tags = elem.get("tags", {})
            elat, elng = _element_coords(elem)
            if elat is None:
                continue
            dist_m = haversine_m(lat, lng, elat, elng)

            if "highway" in tags:
                rtype = _classify_highway(tags.get("highway"))
                if best_road_dist is None or dist_m < best_road_dist - 15 or (
                    abs(dist_m - best_road_dist) <= 15
                    and ROAD_TYPE_RANK.get(rtype, 0) > ROAD_TYPE_RANK.get(best_road_type, 0)
                ):
                    best_road_dist = dist_m
                    best_road_type = rtype
            elif "waterway" in tags:
                if best_river_dist is None or dist_m < best_river_dist:
                    best_river_dist = dist_m
            else:
                amenity = tags.get("amenity") or tags.get("shop") or "facility"
                name = tags.get("name") or amenity.replace("_", " ").title()
                poi_candidates.append(
                    {
                        "name": name,
                        "category": amenity.replace("_", " ").title(),
                        "lat": round(elat, 6),
                        "lng": round(elng, 6),
                        "distance_km": round(dist_m / 1000.0, 2),
                    }
                )

        seen = set()
        poi_candidates.sort(key=lambda item: item["distance_km"])
        for poi in poi_candidates:
            key = (poi["name"].lower(), poi["category"].lower())
            if key in seen:
                continue
            seen.add(key)
            facilities.append(poi)
            if len(facilities) >= 8:
                break

        for idx, poi in enumerate(facilities):
            if idx < 3:
                poi["driving_km"] = fetch_osrm_driving_km(lat, lng, poi["lat"], poi["lng"], timeout=4)
            else:
                poi["driving_km"] = None
    else:
        note = "Overpass API unavailable; town distance computed locally/OSRM."

    return {
        "ok": ok,
        "note": note,
        "nearest_road_type": best_road_type,
        "nearest_road_dist_m": round(best_road_dist, 1) if best_road_dist is not None else None,
        "nearest_river_dist_m": round(best_river_dist, 1) if best_river_dist is not None else None,
        "nearest_town_dist_km": town_info["effective_km"],
        "town_info": town_info,
        "nearby_facilities": facilities,
    }
