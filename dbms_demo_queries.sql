-- =====================================================================
-- GEOBUILD — MYSQL 8.0 WORKBENCH DEMO & VIVA SQL SCRIPT
-- Pilot Scope: Kuttikkanam (Peermade Village, Peermade Taluk, Idukki)
-- =====================================================================
-- Step 1: Run this CREATE DATABASE statement first in MySQL Workbench.
-- Step 2: Set DB_PASSWORD in .env, then run:
--           python manage.py migrate
--           python manage.py seed_geobuild
--         (Django creates all 13 normalized tables with PK/FK constraints
--          and inserts realistic Kuttikkanam seed records.)
-- Step 3: Run the verification, CRUD, JOIN, filtering, and aggregate
--         queries below inside MySQL Workbench for your DBMS demo/viva.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS geobuild_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE geobuild_db;

-- ---------------------------------------------------------------------
-- 1. VERIFY ALL 13 CORE GEOBUILD TABLES EXIST
-- ---------------------------------------------------------------------
SHOW TABLES;

-- Check table structures (Primary Keys, Foreign Keys, Data Types)
DESCRIBE user;
DESCRIBE agent_profile;
DESCRIBE agent_review;
DESCRIBE land_plot;
DESCRIBE plot_image;
DESCRIBE demo_legal_record;
DESCRIBE plot_cluster;
DESCRIBE plot_geo_analysis;
DESCRIBE hazard_layer;
DESCRIBE plot_hazard_check;
DESCRIBE suitability_rule;
DESCRIBE plot_suitability_result;
DESCRIBE enquiry;

-- ---------------------------------------------------------------------
-- 2. INSERT (Create a new simulated Demo Legal Registry record)
-- ---------------------------------------------------------------------
INSERT INTO demo_legal_record (village, block_number, survey_number, has_active_case, case_details, updated_at)
VALUES ('Peermade', '24', '401/1A', 0, 'Sample clear record inserted via MySQL Workbench.', NOW());

-- ---------------------------------------------------------------------
-- 3. SELECT + FILTERING (Retrieve records with WHERE & ORDER BY)
-- ---------------------------------------------------------------------
SELECT plot_id, title, block_number, survey_number, area_cents, price_per_cent,
       (area_cents * price_per_cent) AS total_price, status
FROM land_plot
WHERE status = 'APPROVED'
  AND price_per_cent <= 250000
ORDER BY price_per_cent ASC;

-- ---------------------------------------------------------------------
-- 4. UPDATE (Modify the sample Demo Legal record)
-- ---------------------------------------------------------------------
UPDATE demo_legal_record
SET has_active_case = 1,
    case_details = 'Updated in MySQL Workbench: simulated dispute check.',
    updated_at = NOW()
WHERE village = 'Peermade'
  AND block_number = '24'
  AND survey_number = '401/1A';

-- Verify UPDATE
SELECT * FROM demo_legal_record
WHERE village = 'Peermade' AND block_number = '24' AND survey_number = '401/1A';

-- ---------------------------------------------------------------------
-- 5. DELETE (Remove the sample record inserted above)
-- ---------------------------------------------------------------------
DELETE FROM demo_legal_record
WHERE village = 'Peermade'
  AND block_number = '24'
  AND survey_number = '401/1A';

-- ---------------------------------------------------------------------
-- 6. MULTI-TABLE INNER / LEFT JOIN QUERIES
-- ---------------------------------------------------------------------
-- 6A. Approved Plots + Agent Info + Geo Analysis + ML Cluster
SELECT
    p.plot_id,
    p.title,
    CONCAT('Blk ', p.block_number, ' / Sy ', p.survey_number) AS survey_ref,
    a.agency_name,
    u.username AS agent_username,
    g.elevation_m,
    g.slope_deg,
    g.landslide_risk,
    g.flood_risk,
    g.soil_type,
    c.cluster_name
FROM land_plot p
INNER JOIN agent_profile a ON p.agent_id = a.agent_id
INNER JOIN user u ON a.user_id = u.user_id
LEFT JOIN plot_geo_analysis g ON p.plot_id = g.plot_id
LEFT JOIN plot_cluster c ON g.cluster_id = c.cluster_id
WHERE p.status = 'APPROVED'
ORDER BY p.plot_id;

-- 6B. N:M Suitability Results (Plot <-> Rule via plot_suitability_result)
SELECT
    p.title,
    r.category,
    sr.score,
    sr.rating,
    r.reference_guideline
FROM plot_suitability_result sr
INNER JOIN plot_geo_analysis g ON sr.analysis_id = g.analysis_id
INNER JOIN land_plot p ON g.plot_id = p.plot_id
INNER JOIN suitability_rule r ON sr.rule_id = r.rule_id
WHERE p.status = 'APPROVED'
  AND r.category = 'RESIDENTIAL'
ORDER BY sr.score DESC;

-- 6C. N:M Hazard Layer Checks (Plot <-> Hazard Layer via plot_hazard_check)
SELECT
    p.title,
    h.name AS hazard_layer,
    h.layer_type,
    hc.detected_risk_level
FROM plot_hazard_check hc
INNER JOIN plot_geo_analysis g ON hc.analysis_id = g.analysis_id
INNER JOIN land_plot p ON g.plot_id = p.plot_id
INNER JOIN hazard_layer h ON hc.layer_id = h.layer_id
ORDER BY p.title, h.layer_type;

-- ---------------------------------------------------------------------
-- 7. AGGREGATE QUERIES (AVG, COUNT, MIN, MAX, GROUP BY)
-- ---------------------------------------------------------------------
-- 7A. Average Rating & Review Count per Verified Agent
SELECT
    a.agent_id,
    COALESCE(a.agency_name, u.username) AS agent_name,
    a.verification_status,
    COUNT(DISTINCT rv.review_id) AS review_count,
    ROUND(AVG(rv.rating), 2) AS avg_rating,
    COUNT(DISTINCT p.plot_id) AS total_plots
FROM agent_profile a
INNER JOIN user u ON a.user_id = u.user_id
LEFT JOIN agent_review rv ON a.agent_id = rv.agent_id
LEFT JOIN land_plot p ON a.agent_id = p.agent_id
GROUP BY a.agent_id, agent_name, a.verification_status
ORDER BY avg_rating DESC;

-- 7B. Plot Count & Average Price per K-Means ML Cluster
SELECT
    c.cluster_id,
    c.cluster_name,
    COUNT(p.plot_id) AS plot_count,
    ROUND(AVG(p.price_per_cent), 2) AS avg_price_per_cent,
    ROUND(AVG(g.slope_deg), 2) AS avg_slope_deg
FROM plot_cluster c
LEFT JOIN plot_geo_analysis g ON c.cluster_id = g.cluster_id
LEFT JOIN land_plot p ON g.plot_id = p.plot_id AND p.status = 'APPROVED'
GROUP BY c.cluster_id, c.cluster_name
ORDER BY c.cluster_id;

-- 7C. Plot Counts Grouped by Status (Admin Dashboard KPI Summary)
SELECT status, COUNT(*) AS total_plots
FROM land_plot
GROUP BY status
ORDER BY total_plots DESC;
