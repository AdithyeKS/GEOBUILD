"""Shared domain constants for the GeoBuild Kuttikkanam pilot."""

PILOT_DISTRICT = "Idukki"
PILOT_TALUK = "Peermade"
PILOT_VILLAGE = "Peermade"
PILOT_PLACE = "Kuttikkanam"

KUTTIKKANAM_CENTER = (9.5850, 76.9730)
KUTTIKKANAM_MIN_LAT = 9.5400
KUTTIKKANAM_MAX_LAT = 9.6300
KUTTIKKANAM_MIN_LNG = 76.9200
KUTTIKKANAM_MAX_LNG = 77.0300

# O(1) dictionary lookup for hazard risk ordinal ranking
RISK_RANK = {
    "UNKNOWN": 0,
    "LOW": 1,
    "MODERATE": 2,
    "HIGH": 3,
}

# Road hierarchy ranking (higher = better access)
ROAD_TYPE_RANK = {
    "NONE": 0,
    "TRACK": 1,
    "LOCAL_ROAD": 2,
    "MAIN_ROAD": 3,
    "HIGHWAY": 4,
}

# Local Kuttikkanam zone-based soil lookup dictionary (with optional agent override)
SOIL_ZONE_LOOKUP = {
    "ridge": "Lateritic Forest Loam (Acidic, Well-Drained)",
    "valley": "Alluvial Clay Loam (Moisture-Retentive)",
    "plantation": "Humus-Rich Forest Loam (Tea/Cardamom Belt)",
    "slope": "Gravelly Lateritic Loam (Erosion-Prone)",
    "town": "Red Lateritic Loam (Compacted Urban Margin)",
    "default": "Forest Loam / Lateritic Loam (Kuttikkanam Default)",
}

# Reference towns inside/near the pilot scope for OSRM driving distances
REFERENCE_TOWNS = [
    ("Kuttikkanam Town", 9.5831, 76.9718),
    ("Peermade Town", 9.5692, 76.9863),
]

SUITABILITY_DISCLAIMER = (
    "Preliminary Decision Support Only — Not an official Panchayat permit or engineering survey."
)
DEMO_LEGAL_DISCLAIMER = "Simulated Legal Check (Demo Registry)"
ENTE_BHOOMI_URL = "https://entebhoomi.kerala.gov.in/"
