"""K-Means Clustering ML pipeline integrated directly inside Django.

Persists cluster labels in MySQL (PLOT_CLUSTER) and model metadata
(Silhouette Score, k, n_samples, timestamps, centroid summaries) in
media/ml/ml_metadata.json so the core schema stays strictly at 13 tables.
"""
import json
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from django.conf import settings
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from core.constants import RISK_RANK

FEATURE_COLUMNS = [
    "elevation_m",
    "slope_deg",
    "annual_rainfall_mm",
    "nearest_road_dist_m",
    "nearest_river_dist_m",
    "nearest_town_dist_km",
    "nearest_facility_km",
    "landslide_risk_num",
    "flood_risk_num",
]


def _extract_feature_rows(analyses):
    rows = []
    for a in analyses:
        facilities = a.nearby_facilities or []
        nearest_fac = (
            min((float(f.get("distance_km")) for f in facilities if f.get("distance_km") is not None), default=np.nan)
            if isinstance(facilities, list) and facilities
            else np.nan
        )
        rows.append(
            {
                "analysis_id": a.analysis_id,
                "plot_id": a.plot_id,
                "elevation_m": a.elevation_m if a.elevation_m is not None else np.nan,
                "slope_deg": a.slope_deg if a.slope_deg is not None else np.nan,
                "annual_rainfall_mm": a.annual_rainfall_mm if a.annual_rainfall_mm is not None else np.nan,
                "nearest_road_dist_m": a.nearest_road_dist_m if a.nearest_road_dist_m is not None else np.nan,
                "nearest_river_dist_m": a.nearest_river_dist_m if a.nearest_river_dist_m is not None else np.nan,
                "nearest_town_dist_km": a.nearest_town_dist_km if a.nearest_town_dist_km is not None else np.nan,
                "nearest_facility_km": nearest_fac,
                "landslide_risk_num": RISK_RANK.get(a.landslide_risk, 1),
                "flood_risk_num": RISK_RANK.get(a.flood_risk, 1),
            }
        )
    return pd.DataFrame(rows)


def _describe_cluster(sub_df):
    """Generate a human-readable environmental profile label for a cluster."""
    avg_slope = float(sub_df["slope_deg"].mean()) if not sub_df["slope_deg"].isna().all() else 0
    avg_town = float(sub_df["nearest_town_dist_km"].mean()) if not sub_df["nearest_town_dist_km"].isna().all() else 0
    avg_risk = float(sub_df["landslide_risk_num"].mean())
    avg_elev = float(sub_df["elevation_m"].mean()) if not sub_df["elevation_m"].isna().all() else 0

    if avg_risk >= 2.2 or avg_slope >= 18:
        name = "Steep / Hazard-Sensitive Highland"
    elif avg_town <= 2.2 and avg_slope <= 12:
        name = "Accessible Town-Margin Gentle Terrain"
    elif avg_elev >= 1090:
        name = "High-Elevation Plantation Ridge"
    else:
        name = "Moderate-Slope Balanced Plot"

    desc = (
        f"Avg elev {avg_elev:.0f} m, slope {avg_slope:.1f}°, "
        f"town {avg_town:.2f} km, risk index {avg_risk:.2f}/3"
    )
    return name, desc


def load_ml_metadata():
    path = settings.ML_METADATA_PATH
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def _save_ml_metadata(payload):
    path = settings.ML_METADATA_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


def train_plot_clusters(requested_k=3):
    """Train K-Means clustering on approved plots and persist labels + metrics."""
    from core.models import PlotCluster, PlotGeoAnalysis

    analyses = list(
        PlotGeoAnalysis.objects.select_related("plot").filter(plot__status="APPROVED")
    )
    n_samples = len(analyses)
    if n_samples < 3:
        meta = {
            "ok": False,
            "message": f"At least 3 approved analyzed plots are required for K-Means (found {n_samples}).",
            "n_samples": n_samples,
            "k": 0,
            "silhouette_score": None,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "clusters": [],
        }
        _save_ml_metadata(meta)
        return meta

    df = _extract_feature_rows(analyses)
    X_raw = df[FEATURE_COLUMNS].copy()

    # Impute missing numeric features with column median (fallback 0.0 if whole column is NaN)
    for col in FEATURE_COLUMNS:
        if X_raw[col].isna().all():
            X_raw[col] = 0.0
        else:
            X_raw[col] = X_raw[col].fillna(X_raw[col].median())

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_raw.values)

    k = max(2, min(int(requested_k), n_samples - 1, 5))
    model = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = model.fit_predict(X_scaled)
    df["cluster_id"] = labels

    unique_labels = set(labels.tolist())
    if len(unique_labels) >= 2 and n_samples > len(unique_labels):
        sil = round(float(silhouette_score(X_scaled, labels)), 4)
    else:
        sil = None

    # Update PlotCluster table and assign each PlotGeoAnalysis
    cluster_summaries = []
    used_names = {}
    for cid in sorted(unique_labels):
        sub_df = df[df["cluster_id"] == cid]
        cname, cdesc = _describe_cluster(sub_df)
        count = used_names.get(cname, 0) + 1
        used_names[cname] = count
        if count > 1:
            cname = f"{cname} ({count})"

        cluster_obj, _ = PlotCluster.objects.update_or_create(
            cluster_id=int(cid),
            defaults={"cluster_name": cname, "description": cdesc},
        )
        analysis_ids = sub_df["analysis_id"].tolist()
        PlotGeoAnalysis.objects.filter(analysis_id__in=analysis_ids).update(cluster=cluster_obj)

        cluster_summaries.append(
            {
                "cluster_id": int(cid),
                "cluster_name": cname,
                "description": cdesc,
                "plot_count": int(len(sub_df)),
            }
        )

    # Remove stale cluster rows not used in latest run (optional hygiene)
    PlotCluster.objects.exclude(cluster_id__in=[int(c) for c in unique_labels]).delete()

    meta = {
        "ok": True,
        "message": f"Trained K-Means (k={k}) across {n_samples} approved plots.",
        "n_samples": n_samples,
        "k": k,
        "silhouette_score": sil,
        "features_used": FEATURE_COLUMNS,
        "random_state": 42,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "clusters": cluster_summaries,
    }
    _save_ml_metadata(meta)
    return meta
