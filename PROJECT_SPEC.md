# GEOBUILD — MASTER PROJECT SPECIFICATION & BUILD BLUEPRINT (REFINED)

## 1. PROJECT OVERVIEW & PILOT SCOPE

* **Project Title:** GeoBuild — A Unified Location-Based Land Discovery and Suitability Analysis System.
* **Core Goal:** A single trusted web platform combining verified land listings with automated geographical, climate, disaster-hazard, nearby-facility, and preliminary suitability analysis.
* **Customer Requirement Basis:** Designed around requirements from an Independent Real Estate Agent (**Regi P**, Kerala) needing an agent-friendly platform with verified listings, automated location insights, and landowner-to-agent discovery.
* **Strict Regional Pilot Scope:** Locked to **Kuttikkanam** (`Peermade Village`, `Peermade Taluk`, `Idukki District`, Kerala).
  * **Leaflet.js Map Center:** `[9.5850, 76.9730]`
  * **Leaflet.js Max Bounds (Locked, also validated server-side):** South-West `[9.5400, 76.9200]` to North-East `[9.6300, 77.0300]`
  * **Pre-filled Revenue Fields:** District = `Idukki`, Taluk = `Peermade`, Village = `Peermade`.

---

## 2. MANDATORY TECHNICAL STACK & ACADEMIC COMPLIANCE

### A. Application Development
* **Backend:** Python 3.10+ with **Django** (`AUTH_USER_MODEL = 'core.User'` configured prior to initial migration).
* **Frontend:** HTML5, CSS3, JavaScript (ES6), **Bootstrap 5**, and **Leaflet.js**.
* **Core Requirements:** Secure authentication & hashed passwords, role-based access control (`ADMIN`, `AGENT`, `USER`), object-level ownership checks, dedicated role dashboards, protected ID proof download view, and full CRUD across plots, agents, reviews, enquiries, hazard layers, suitability rules, and demo legal records.

### B. Database Management System (DBMS)
* **Database:** **MySQL 8.0+** (with `JSONField` support) connected via `mysqlclient` (or `PyMySQL` fallback on Windows if native compilation is unavailable).
* **Design:** **13 normalized (3NF) relational tables** with Primary Keys, Foreign Keys, `1:1`, `1:N`, and `N:M` relationships.
  * *Read-optimization note:* `PLOT_GEO_ANALYSIS.suitability_scores` (JSONField) and `landslide_risk` / `flood_risk` act as **intentional read-through caches** synced from normalized tables `PLOT_SUITABILITY_RESULT` and `PLOT_HAZARD_CHECK` to speed up map filtering, plot comparison, and ML extraction.
* **ML Metadata Persistence:** Core MySQL schema remains strictly **13 tables**; K-Means model metadata (`silhouette_score`, `k`, `n_samples`, `features_used`, `cluster_summaries`, `trained_at`) is persisted in `media/ml/ml_metadata.json`.
* **Queries:** ORM/SQL `JOIN`s (`select_related`, `prefetch_related`), multi-criteria filtering, and aggregate queries (`AVG(rating)` for agent reviews, `COUNT()` for admin dashboard stats).

### C. Data Structures & Algorithms (Implemented in Live App Logic)
1. **Priority Queue (`heapq`):** Used in `core/services/nearest_agent.py` to retrieve top-K nearest verified agents in $O(N \log K)$ based on Haversine distance.
2. **Hash Table / Dictionary (`dict` & MySQL `JSONField`):** `O(1)` lookup of hazard risk rankings (`{'UNKNOWN': 0, 'LOW': 1, 'MODERATE': 2, 'HIGH': 3}`), KPBR scoring weights, cached climate summaries, soil lookup defaults, and suitability scores.
3. **Lists:** Store, filter, and sort approved plots, nearby facilities, agent reviews, and Pass/Warning/Fail suitability checklists.
4. **Graph & Shortest Path (OSRM / OSM Road Graph):** OpenStreetMap road networks queried externally via **OSRM** (Contraction Hierarchies / MLD shortest-path routing over OSM weighted graphs) for driving distances (`km`) to towns and facilities. *(Note: OSRM executes graph routing remotely; GeoBuild's Python layer implements Haversine, `heapq` top-K selection, and Shapely point-in-polygon.)*
5. **Geospatial Algorithms:** **Haversine Formula** (straight-line distance for facilities & nearest agents) and **Shapely Point-in-Polygon** (checking if plot coordinates fall inside KSDMA KML/GeoJSON hazard polygons).

### D. Machine Learning (Integrated Directly in Django — NOT Notebook-Only)
* **Libraries:** `pandas`, `numpy`, `scikit-learn`.
* **Algorithm:** **K-Means Clustering** (`random_state=42`, `n_init=10`) to group approved Kuttikkanam plots with similar geographical, terrain, hazard, and accessibility characteristics.
* **Input Features (from `PLOT_GEO_ANALYSIS`):** `elevation_m`, `slope_deg`, `annual_rainfall_mm`, `nearest_road_dist_m`, `nearest_river_dist_m`, `nearest_town_dist_km`, facility distances, and numerically encoded `landslide_risk` & `flood_risk` *(raw `latitude`/`longitude` excluded from distance clustering by default so groups reflect environmental/suitability similarity rather than pure neighborhood proximity)*.
* **Pipeline:** Missing-value imputation (median) → `StandardScaler` scaling → dynamic safe `k` selection (`k = min(3, n_samples - 1)`) → `KMeans` training → Evaluation via **Silhouette Score** (guarded when `n_unique_labels < 2`) → Save cluster labels & descriptions to `PLOT_CLUSTER`, link to `PLOT_GEO_ANALYSIS`, persist run metrics to `media/ml/ml_metadata.json` → Display live on **Plot Comparison**, **Plot Detail**, and **Admin ML Dashboard**.

---

## 3. EXTERNAL FREE APIs & DATA SOURCES (ZERO PAID KEYS)

All external APIs include short timeouts (5–8 s), graceful fallbacks (never crashing plot submission), and result caching in `PLOT_GEO_ANALYSIS`:

1. **OpenStreetMap (Overpass API — Combined Query):** Single combined Overpass request per plot fetching nearest road type & distance, nearest river/stream distance, and nearby POIs (hospitals, schools, markets) with timeout fallback.
2. **OSRM Public Routing API:** Shortest road driving distance (`km`) from plot to nearest town (`Kuttikkanam` / `Peermade`) and nearby facilities.
3. **Open-Meteo API:**
   * *Archive API (ERA5):* Past 1 year daily max/min temperature and precipitation on plot submission, cached in `PLOT_GEO_ANALYSIS.climate_summary`.
   * *Forecast API:* Live weather (temperature, humidity, wind speed, weather condition) on Plot Detail page.
   * *Elevation API (`/v1/elevation`):* Plot elevation (`m`) plus 4 central-difference offset samples (~60 m N/S/E/W) for DEM-based terrain slope estimation (`deg`). *(Documented as preliminary DEM estimate, not an engineering survey.)*
4. **Local Soil Lookup (`soil_type`):** Static Kuttikkanam zone-based soil lookup dictionary/default (e.g., *Forest Loam / Lateritic Loam*) with an optional agent override on the plot submission form.
5. **KSDMA Hazard Layers (Local Admin Upload):** Admin uploads `.geojson` or `.kml` files for Kuttikkanam Landslide and Flood Susceptibility. GeoJSON parsed via `json` + `shapely.geometry.shape`; KML parsed via Python built-in `xml.etree.ElementTree` into Shapely polygons (WGS84 / EPSG:4326 `[lon, lat]`).
6. **Demo Legal Registry & Ente Bhoomi:** Local MySQL table (`DEMO_LEGAL_RECORD`) checked by `(village, block_number, survey_number)` paired with a direct **"Verify on Ente Bhoomi"** link (`https://entebhoomi.kerala.gov.in/`).

---

## 4. USER ROLES & COMPLETE WORKFLOWS

### Role 1: Admin (`role = 'ADMIN'`)
* Admin Dashboard KPIs (total users, pending agents, pending/approved plots, total enquiries, latest ML Silhouette Score & training timestamp from `media/ml/ml_metadata.json`).
* Manage Users (activate/deactivate accounts).
* Verify Agents / Agencies: Inspect protected ID proof (via `@admin_required` view) and pinned service area → `APPROVED`, `REJECTED`, or `CORRECTION` with `admin_remarks`.
* Review Land Listings: Inspect plot details, photos, supporting docs, geo analysis, and Demo Legal status → `APPROVED`, `REJECTED`, or `CORRECTION` with `admin_remarks`.
* Upload & manage **KSDMA Hazard Layers** (`.geojson` / `.kml`, validated size/geometry/CRS).
* Manage **Suitability Rules** (KPBR 2019 & KSDMA thresholds and `scoring_weights` validated to sum to 100).
* Manage **Demo Legal Registry** records (CRUD for Survey Numbers with Clear/Disputed flags).
* Trigger K-Means ML model retraining & monitor enquiries/reviews.

### Role 2: Real Estate Agent / Agency (`role = 'AGENT'`)
* **Strict Rule:** ONLY Admin-verified agents (`verification_status = 'APPROVED'`) can submit land plots.
* Register as Independent Agent (`agency_name` optional) or Agency, pin service area within Kuttikkanam bounds, upload ID proof (extension & size validated).
* Track verification status & `admin_remarks`; update profile/ID proof and resubmit if `CORRECTION` is requested.
* **Add/Edit Land Plot:** Ownership-verified CRUD. Pin plot within Kuttikkanam bounds (enforced client-side AND server-side), enter title, description, area (cents), price per cent, block & survey number (`CharField`, supports subdivisions like `124/2A`, pre-filled Idukki/Peermade fields), optional `soil_type` override, water & electricity availability, multiple photos, supporting document.
* **On Submission (Automated Pipeline):**
  1. Demo Legal Registry check (`DEMO_LEGAL_RECORD`).
  2. Combined OSM Overpass + OSRM + Open-Meteo Elevation (DEM slope) + Open-Meteo Archive fetch (with fallbacks).
  3. Local Kuttikkanam `soil_type` lookup (unless agent supplied an override).
  4. Shapely point-in-polygon check against active `HAZARD_LAYER` files → `PLOT_HAZARD_CHECK`.
  5. KPBR/KSDMA Suitability Rule Engine evaluation for all 5 categories → `PLOT_SUITABILITY_RESULT` & cached in `PLOT_GEO_ANALYSIS`.
  6. Save plot with `status = 'PENDING'` for Admin approval.
* Re-run analysis manually if external APIs previously timed out.
* Mark own plots as `SOLD` / `UNAVAILABLE` / `APPROVED`.
* View and reply to own `BUY_INQUIRY` and `LIST_LAND_REQUEST` enquiries.

### Role 3: General User — Buyers & Landowners (`role = 'USER'`)
* Register, log in, and edit profile.
* **Map & Search:** View ONLY `APPROVED` plots on the Kuttikkanam Leaflet.js map; filter by price per cent, area (cents), utilities, suitability category & min score, and Survey Number.
* **Plot Detail Page:** Photos, dynamic `total_price` (`area_cents × price_per_cent`), cached geo/soil/climate/hazard data, **live Open-Meteo weather**, nearby facilities (Haversine + OSRM driving distances), **Demo Legal Check badge** (clearly labeled as simulated Demo Registry) + **"Verify on Ente Bhoomi"** link, **K-Means ML Cluster badge**.
* **Multi-Purpose Suitability Analysis:** Switch between **Residential, Commercial/Market, Hospital, Office, and Agriculture** (0–100 score + transparent **Pass / Warning / Fail** checklist).
* **Compare Plots:** Select 2–3 approved plots side-by-side (price, area, utilities, hazard risk, nearby facilities, suitability scores, **K-Means ML Cluster**).
* **Download PDF Report:** Generate and download preliminary suitability report (`xhtml2pdf`).
* **Enquiries:** Send `BUY_INQUIRY` to listing agent and view replies.
* **Find Nearest Verified Agent (Landowners):** Pin location on Kuttikkanam map → Haversine + `heapq` Priority Queue lists verified agents sorted by **Nearest Distance** or **Highest Average Rating** → Send `LIST_LAND_REQUEST` → Submit 1–5 star review (1 review per user per agent).

---

## 5. COMPLETE 13-TABLE NORMALIZED (3NF) MYSQL SCHEMA

1. **`USER`** (`core.User`, extends `AbstractUser`): `user_id` (PK), `username` (UNIQUE), `email` (UNIQUE), `password`, `role` (`ADMIN`/`AGENT`/`USER`), `phone`.
2. **`AGENT_PROFILE`**: `agent_id` (PK), `user_id` (1:1 → `USER`), `agency_name` (NULL), `service_area_name` (default `'Kuttikkanam'`), `service_lat` (Decimal 9,6), `service_lng` (Decimal 9,6), `id_proof` (FileField), `verification_status` (`PENDING`/`APPROVED`/`REJECTED`/`CORRECTION`), `admin_remarks` (Text, NULL), `verified_at` (DateTime, NULL).
3. **`AGENT_REVIEW`**: `review_id` (PK), `agent_id` (FK → `AGENT_PROFILE`), `user_id` (FK → `USER`), `rating` (1–5), `comment` (Text, NULL), `created_at` (DateTime). Constraint: `unique_together = ('agent', 'user')`.
4. **`LAND_PLOT`**: `plot_id` (PK), `agent_id` (FK → `AGENT_PROFILE`), `title`, `description`, `area_cents` (Decimal 10,2), `price_per_cent` (Decimal 12,2), `latitude` (Decimal 9,6), `longitude` (Decimal 9,6), `village` (default `'Peermade'`), `block_number` (CharField), `survey_number` (CharField), `water_availability` (`WELL`/`PIPE`/`BOTH`/`NONE`), `electricity_availability` (`AVAILABLE`/`NEARBY`/`NONE`), `supporting_document` (FileField, NULL), `status` (`PENDING`/`APPROVED`/`REJECTED`/`CORRECTION`/`SOLD`/`UNAVAILABLE`), `admin_remarks` (Text, NULL), `created_at`. Constraint: `unique_together = ('village', 'block_number', 'survey_number')`. `@property total_price` (never stored).
5. **`PLOT_IMAGE`**: `image_id` (PK), `plot_id` (FK → `LAND_PLOT`), `image_path` (ImageField), `is_primary` (Boolean).
6. **`DEMO_LEGAL_RECORD`**: `record_id` (PK), `village` (default `'Peermade'`), `block_number` (CharField), `survey_number` (CharField), `has_active_case` (Boolean), `case_details` (CharField 255), `updated_at`. Constraint: `unique_together = ('village', 'block_number', 'survey_number')`.
7. **`PLOT_CLUSTER`**: `cluster_id` (PK), `cluster_name` (CharField 100), `description` (CharField 255, blank=True).
8. **`PLOT_GEO_ANALYSIS`**: `analysis_id` (PK), `plot_id` (1:1 → `LAND_PLOT`), `cluster_id` (FK → `PLOT_CLUSTER`, NULL), `elevation_m`, `slope_deg`, `annual_rainfall_mm`, `nearest_road_type` (`HIGHWAY`/`MAIN_ROAD`/`LOCAL_ROAD`/`TRACK`/`NONE`), `nearest_road_dist_m`, `nearest_river_dist_m`, `nearest_town_dist_km`, `landslide_risk` (`LOW`/`MODERATE`/`HIGH`/`UNKNOWN`), `flood_risk` (`LOW`/`MODERATE`/`HIGH`/`UNKNOWN`), `soil_type` (CharField 100), `climate_summary` (JSONField), `nearby_facilities` (JSONField), `suitability_scores` (JSONField), `analyzed_at`.
9. **`HAZARD_LAYER`**: `layer_id` (PK), `name`, `layer_type` (`LANDSLIDE`/`FLOOD`), `geojson_file` (FileField — accepts `.geojson` or `.kml`), `is_active` (Boolean), `uploaded_at`.
10. **`PLOT_HAZARD_CHECK`**: Surrogate PK + `unique_together = ('analysis', 'layer')`, `analysis_id` (FK → `PLOT_GEO_ANALYSIS`), `layer_id` (FK → `HAZARD_LAYER`), `detected_risk_level`, `checked_at`.
11. **`SUITABILITY_RULE`**: `rule_id` (PK), `category` (UNIQUE: `RESIDENTIAL`/`COMMERCIAL`/`HOSPITAL`/`OFFICE`/`AGRICULTURE`), `reference_guideline`, `max_slope_deg`, `min_river_dist_m`, `allowed_road_types` (JSONField), `max_allowed_landslide_risk`, `require_water` (Boolean), `require_electricity` (Boolean), `scoring_weights` (JSONField validated to sum to 100).
12. **`PLOT_SUITABILITY_RESULT`**: Surrogate PK + `unique_together = ('analysis', 'rule')`, `analysis_id` (FK → `PLOT_GEO_ANALYSIS`), `rule_id` (FK → `SUITABILITY_RULE`), `score` (0–100), `rating` (`PASS`/`WARNING`/`FAIL`), `evaluated_at`.
13. **`ENQUIRY`**: `enquiry_id` (PK), `user_id` (FK → `USER`), `agent_id` (FK → `AGENT_PROFILE`), `plot_id` (FK → `LAND_PLOT`, NULL), `enquiry_type` (`BUY_INQUIRY`/`LIST_LAND_REQUEST`), `message`, `reply` (Text, NULL), `replied_at` (DateTime, NULL), `created_at`.

---

## 6. SECURITY & MANDATORY GUARDRAILS

* **Server-Side Bounds Check:** Enforce `9.5400 <= lat <= 9.6300` and `76.9200 <= lng <= 77.0300` in Django forms/models.
* **Ownership Checks:** Verified agents may only edit, delete, toggle status, or reply to their *own* plots and enquiries.
* **Upload Validation:** Extension & size checks for ID proofs (`.pdf`/`.jpg`/`.png`, ≤5 MB), supporting docs (`.pdf`/`.jpg`/`.png`, ≤10 MB), plot images (`.jpg`/`.jpeg`/`.png`/`.webp`, ≤5 MB), and hazard layers (`.geojson`/`.json`/`.kml`, ≤10 MB).
* **Protected ID Proofs:** Serve agent `id_proof` files via an `@admin_required` (or owning agent) Django view rather than public unauthenticated `/media/` links.
* **Secrets Management:** Load `SECRET_KEY`, `DEBUG`, and MySQL credentials from `.env` via `python-dotenv`.
* **Mandatory Disclaimers:**
  * Suitability pages & PDF: *"Preliminary Decision Support Only — Not an official Panchayat permit or engineering survey."*
  * Legal section: *"Simulated Legal Check (Demo Registry)"* next to **"Verify on Ente Bhoomi"**.
