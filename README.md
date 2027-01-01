# GeoBuild — Architectural GIS & Land Discovery System

A unified location-based land discovery, automated geospatial/climate/hazard analysis, and preliminary suitability platform built with **Django**, **MySQL 8.0**, **Leaflet.js**, **Bootstrap 5**, and **Scikit-Learn K-Means Clustering**.

## Pilot Region
* **Kuttikkanam** (`Peermade Village`, `Peermade Taluk`, `Idukki District`, Kerala)
* Locked bounds: `[9.5400, 76.9200]` to `[9.6300, 77.0300]`

## Key Features
* **Architectural GIS Studio UI:** Deep forest charcoal theme, custom concentric hex-contour SVG logo, zero-lag CSS 3D isometric Kuttikkanam terrain hero, interactive 3D map tilt toggle, radar-pulsing pin, and smooth `flyTo` camera flights.
* **Live Interactive Map & On-Demand Routing:** Free Street & Buildings (`OpenStreetMap DE`), high-resolution Aerial Satellite (`Esri World Imagery` + labels), and Terrain (`Esri World Topo`) layers — zero API keys required. Click any spot to inspect live weather, elevation, DEM slope, soil lookup, and draw exact **OSRM road routes** to nearby **Hospitals, Schools, Markets & Shops, and Transit & Essentials**.
* **Role-Based Platform (Admin, Verified Agent, General User):**
  * **Buyers / Landowners:** Public browsing, plain-language *Property At a Glance* summaries, 5-category KPBR 2019 suitability checklists, 2–3 plot side-by-side comparison, downloadable PDF suitability reports, `heapq` Nearest Verified Agent discovery, enquiries, and 1–5 star reviews.
  * **Verified Agents:** Kuttikkanam map pin picker, server-side bounds validation, multi-image & document uploads, automated analysis pipeline on submission, and enquiry inbox.
  * **Admin:** Agent & listing approval queues with `admin_remarks`, protected ID proof viewer, KSDMA `.geojson`/`.kml` hazard layer uploader (`shapely` + stdlib `xml.etree.ElementTree`), KPBR suitability rule editor, Demo Legal Registry CRUD, and live K-Means ML retraining.
* **13 Normalized (3NF) MySQL 8.0 Tables** (see `PROJECT_SPEC.md` and `dbms_demo_queries.sql`).
* **Integrated ML:** `StandardScaler` + `KMeans` clustering with persisted Silhouette Score metadata (`media/ml/ml_metadata.json`).

## Quick Local Setup (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
# Edit .env with your MySQL 8.0 credentials and SECRET_KEY
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_geobuild
.\.venv\Scripts\python.exe manage.py runserver
```

## Disclaimers
* **Suitability Analysis:** *Preliminary Decision Support Only — Not an official Panchayat permit or engineering survey.*
* **Legal Registry:** *Simulated Legal Check (Demo Registry)* paired with direct verification link to [Ente Bhoomi](https://entebhoomi.kerala.gov.in/).
