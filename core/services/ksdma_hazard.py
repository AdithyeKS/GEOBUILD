"""KSDMA Hazard Layer parser (GeoJSON + built-in xml.etree KML) & Shapely point-in-polygon check."""
import json
import os
import xml.etree.ElementTree as ET
from shapely.geometry import Point, Polygon, shape
from core.constants import RISK_RANK


def _normalize_risk(raw_value):
    text = str(raw_value or "").upper().strip()
    if any(k in text for k in ("HIGH", "SEVERE", "CRITICAL", "RED", "VERY HIGH")):
        return "HIGH"
    if any(k in text for k in ("MOD", "MEDIUM", "AMBER", "ORANGE", "YELLOW")):
        return "MODERATE"
    if any(k in text for k in ("LOW", "MINIMAL", "SAFE", "GREEN")):
        return "LOW"
    return "MODERATE"


def _parse_kml_features(file_path):
    """Parse KML Polygon Placemarks using Python stdlib xml.etree.ElementTree."""
    features = []
    tree = ET.parse(file_path)
    root = tree.getroot()

    def local_tag(tag):
        return tag.split("}", 1)[-1] if "}" in tag else tag

    for elem in root.iter():
        if local_tag(elem.tag) != "Placemark":
            continue

        props = {}
        name_text = ""
        risk_text = ""
        polygons = []

        for child in elem.iter():
            tag = local_tag(child.tag)
            if tag == "name" and child.text and not name_text:
                name_text = child.text.strip()
            elif tag == "description" and child.text and not risk_text:
                risk_text = child.text.strip()
            elif tag == "SimpleData" and child.attrib.get("name"):
                props[child.attrib["name"]] = (child.text or "").strip()
            elif tag == "Data" and child.attrib.get("name"):
                val_el = next((c for c in child if local_tag(c.tag) == "value"), None)
                if val_el is not None and val_el.text:
                    props[child.attrib["name"]] = val_el.text.strip()
            elif tag == "Polygon":
                coords_els = [c for c in child.iter() if local_tag(c.tag) == "coordinates"]
                if not coords_els or not coords_els[0].text:
                    continue
                ring_pts = []
                for token in coords_els[0].text.strip().split():
                    parts = token.split(",")
                    if len(parts) >= 2:
                        try:
                            lon, lat = float(parts[0]), float(parts[1])
                            ring_pts.append((lon, lat))
                        except ValueError:
                            continue
                if len(ring_pts) >= 3:
                    poly = Polygon(ring_pts)
                    if not poly.is_valid:
                        poly = poly.buffer(0)
                    if poly.is_valid and not poly.is_empty:
                        polygons.append(poly)

        raw_risk = (
            props.get("risk_level")
            or props.get("risk")
            or props.get("SUSCEPTIBILITY")
            or props.get("susceptibility")
            or risk_text
            or name_text
        )
        risk = _normalize_risk(raw_risk)
        for poly in polygons:
            features.append({"geometry": poly, "risk": risk, "name": name_text or "KML Zone"})
    return features


def _parse_geojson_features(file_path):
    """Parse GeoJSON FeatureCollection / Feature polygons into Shapely geometries."""
    with open(file_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    raw_features = []
    if data.get("type") == "FeatureCollection":
        raw_features = data.get("features", [])
    elif data.get("type") == "Feature":
        raw_features = [data]
    elif data.get("type") in ("Polygon", "MultiPolygon"):
        raw_features = [{"type": "Feature", "geometry": data, "properties": {}}]

    features = []
    for feat in raw_features:
        geom_data = feat.get("geometry")
        if not geom_data:
            continue
        geom = shape(geom_data)
        if not geom.is_valid:
            geom = geom.buffer(0)
        if geom.is_empty:
            continue
        props = feat.get("properties") or {}
        raw_risk = (
            props.get("risk_level")
            or props.get("risk")
            or props.get("susceptibility")
            or props.get("SUSCEPTIBILITY")
            or props.get("name")
            or ""
        )
        features.append(
            {
                "geometry": geom,
                "risk": _normalize_risk(raw_risk),
                "name": str(props.get("name", "Hazard Zone")),
            }
        )
    return features


def load_hazard_layer_features(file_path):
    """Dispatch parser by file extension (.geojson/.json vs .kml)."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".kml":
        return _parse_kml_features(file_path)
    if ext in (".geojson", ".json"):
        return _parse_geojson_features(file_path)
    raise ValueError(f"Unsupported hazard layer extension: {ext}")


def validate_hazard_file(file_path):
    """Validate uploaded hazard file contains at least one valid polygon geometry."""
    features = load_hazard_layer_features(file_path)
    if not features:
        raise ValueError("Uploaded file contains no valid Polygon/MultiPolygon geometries.")
    return len(features)


def evaluate_plot_hazards(analysis):
    """Run Shapely point-in-polygon checks against all active HazardLayer records.

    Updates PlotHazardCheck rows and returns cached (landslide_risk, flood_risk).
    """
    from core.models import HazardLayer, PlotHazardCheck

    plot_point = Point(float(analysis.plot.longitude), float(analysis.plot.latitude))
    active_layers = list(HazardLayer.objects.filter(is_active=True))

    if not active_layers:
        return "UNKNOWN", "UNKNOWN"

    agg = {"LANDSLIDE": "LOW", "FLOOD": "LOW"}
    seen_types = set()

    for layer in active_layers:
        seen_types.add(layer.layer_type)
        detected = "LOW"
        try:
            features = load_hazard_layer_features(layer.geojson_file.path)
            best_rank = RISK_RANK["LOW"]
            for feat in features:
                if feat["geometry"].covers(plot_point):
                    cand_risk = feat["risk"]
                    cand_rank = RISK_RANK.get(cand_risk, 1)
                    if cand_rank > best_rank:
                        best_rank = cand_rank
                        detected = cand_risk
        except Exception:
            detected = "UNKNOWN"

        PlotHazardCheck.objects.update_or_create(
            analysis=analysis,
            layer=layer,
            defaults={"detected_risk_level": detected},
        )
        if RISK_RANK.get(detected, 0) > RISK_RANK.get(agg[layer.layer_type], 0):
            agg[layer.layer_type] = detected

    landslide = agg["LANDSLIDE"] if "LANDSLIDE" in seen_types else "UNKNOWN"
    flood = agg["FLOOD"] if "FLOOD" in seen_types else "UNKNOWN"
    return landslide, flood
