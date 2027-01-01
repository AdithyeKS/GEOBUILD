"""Automated test suite covering all 8 GeoBuild build phases."""
import json
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from core.models import (
    AgentProfile,
    AgentReview,
    DemoLegalRecord,
    Enquiry,
    HazardLayer,
    LandPlot,
    PlotCluster,
    PlotGeoAnalysis,
    SuitabilityRule,
    User,
)
from core.services.geo_utils import haversine_km, infer_kuttikkanam_soil, is_within_kuttikkanam
from core.services.ksdma_hazard import load_hazard_layer_features
from core.services.legal_demo import check_demo_legal_status
from core.services.ml_clustering import load_ml_metadata, train_plot_clusters
from core.services.nearest_agent import find_verified_agents
from core.services.pipeline import run_plot_analysis_pipeline


SAMPLE_KML = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <Placemark>
      <name>High Risk Zone</name>
      <ExtendedData>
        <Data name="risk_level"><value>HIGH</value></Data>
      </ExtendedData>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing>
            <coordinates>
              76.96,9.58,0 76.99,9.58,0 76.99,9.60,0 76.96,9.60,0 76.96,9.58,0
            </coordinates>
          </LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
  </Document>
</kml>
"""


class GeoBuildEndToEndTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_user(
            username="admin_t", email="admin_t@test.local", password="pw", role="ADMIN", is_staff=True, is_superuser=True
        )
        self.buyer = User.objects.create_user(
            username="buyer_t", email="buyer_t@test.local", password="pw", role="USER"
        )
        self.agent_user_1 = User.objects.create_user(
            username="agent1", email="agent1@test.local", password="pw", role="AGENT", first_name="Regi", last_name="P"
        )
        self.agent_user_2 = User.objects.create_user(
            username="agent2", email="agent2@test.local", password="pw", role="AGENT", first_name="Maya", last_name="J"
        )
        self.pending_agent_user = User.objects.create_user(
            username="agent_pend", email="pend@test.local", password="pw", role="AGENT"
        )

        self.agent1 = AgentProfile.objects.create(
            user=self.agent_user_1,
            agency_name="HighRange",
            service_lat=Decimal("9.583000"),
            service_lng=Decimal("76.972000"),
            id_proof=SimpleUploadedFile("id1.pdf", b"%PDF-1.4 dummy"),
            verification_status="APPROVED",
            verified_at=datetime.now(timezone.utc),
        )
        self.agent2 = AgentProfile.objects.create(
            user=self.agent_user_2,
            agency_name="Peermade Hub",
            service_lat=Decimal("9.569000"),
            service_lng=Decimal("76.986000"),
            id_proof=SimpleUploadedFile("id2.pdf", b"%PDF-1.4 dummy"),
            verification_status="APPROVED",
            verified_at=datetime.now(timezone.utc),
        )
        self.pending_agent = AgentProfile.objects.create(
            user=self.pending_agent_user,
            service_lat=Decimal("9.590000"),
            service_lng=Decimal("76.990000"),
            id_proof=SimpleUploadedFile("id3.pdf", b"%PDF-1.4 dummy"),
            verification_status="PENDING",
        )

        # Suitability rule
        self.rule_res = SuitabilityRule.objects.create(
            category="RESIDENTIAL",
            reference_guideline="KPBR 2019",
            max_slope_deg=18.0,
            min_river_dist_m=25.0,
            allowed_road_types=["HIGHWAY", "MAIN_ROAD", "LOCAL_ROAD"],
            max_allowed_landslide_risk="MODERATE",
            require_water=True,
            require_electricity=True,
            scoring_weights={"slope": 20, "hazard": 25, "road": 15, "river": 10, "utilities": 20, "town_access": 10},
        )
        SuitabilityRule.objects.create(
            category="COMMERCIAL",
            reference_guideline="KPBR 2019 Commercial",
            max_slope_deg=12.0,
            min_river_dist_m=25.0,
            allowed_road_types=["HIGHWAY", "MAIN_ROAD"],
            max_allowed_landslide_risk="MODERATE",
            require_water=True,
            require_electricity=True,
            scoring_weights={"slope": 15, "hazard": 20, "road": 25, "river": 5, "utilities": 15, "town_access": 20},
        )

        DemoLegalRecord.objects.create(
            village="Peermade", block_number="21", survey_number="10/1", has_active_case=False, case_details="Clear."
        )
        DemoLegalRecord.objects.create(
            village="Peermade", block_number="21", survey_number="10/2", has_active_case=True, case_details="Disputed."
        )

        # Sample GeoJSON hazard layer
        gj = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Steep Test Zone", "risk_level": "HIGH"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[76.960, 9.600], [76.990, 9.600], [76.990, 9.620], [76.960, 9.620], [76.960, 9.600]]],
                    },
                }
            ],
        }
        self.layer = HazardLayer(name="Test Landslide", layer_type="LANDSLIDE", is_active=True)
        self.layer.geojson_file.save("test_ls.geojson", ContentFile(json.dumps(gj).encode("utf-8")), save=True)

        # 3 approved plots for clustering & UI tests
        self.plot1 = self._create_plot(self.agent1, "Plot A", "10/1", "9.583000", "76.972000", 5.0, "HIGHWAY")
        self.plot2 = self._create_plot(self.agent2, "Plot B", "10/2", "9.610000", "76.975000", 24.0, "TRACK")
        self.plot3 = self._create_plot(self.agent1, "Plot C", "10/3", "9.572000", "76.982000", 11.0, "MAIN_ROAD")

    def _create_plot(self, agent, title, survey, lat, lng, slope, road):
        plot = LandPlot.objects.create(
            agent=agent,
            title=title,
            description="Test plot",
            area_cents=Decimal("10.00"),
            price_per_cent=Decimal("150000.00"),
            latitude=Decimal(lat),
            longitude=Decimal(lng),
            village="Peermade",
            block_number="21",
            survey_number=survey,
            water_availability="BOTH",
            electricity_availability="AVAILABLE",
            status="APPROVED",
        )
        run_plot_analysis_pipeline(plot, skip_external=True)
        a = plot.geo_analysis
        a.slope_deg = slope
        a.nearest_road_type = road
        a.save(update_fields=["slope_deg", "nearest_road_type"])
        return plot

    def test_bounds_and_soil_and_total_price(self):
        self.assertTrue(is_within_kuttikkanam(9.5850, 76.9730))
        self.assertFalse(is_within_kuttikkanam(9.9999, 76.9730))
        self.assertEqual(self.plot1.total_price, Decimal("1500000.00"))
        self.assertEqual(infer_kuttikkanam_soil(9.585, 76.973, override="Custom Red Clay"), "Custom Red Clay")
        self.assertIn("Erosion-Prone", infer_kuttikkanam_soil(9.585, 76.973, slope_deg=25))

    def test_suitability_weight_validation(self):
        bad = SuitabilityRule(
            category="OFFICE",
            reference_guideline="Test",
            max_slope_deg=15,
            min_river_dist_m=20,
            allowed_road_types=["MAIN_ROAD"],
            scoring_weights={"slope": 40, "hazard": 40},  # sums to 80 != 100
        )
        with self.assertRaises(ValidationError):
            bad.clean()

    def test_kml_parsing_stdlib_etree(self):
        with tempfile.NamedTemporaryFile(suffix=".kml", mode="w", encoding="utf-8", delete=False) as tf:
            tf.write(SAMPLE_KML)
            path = tf.name
        try:
            feats = load_hazard_layer_features(path)
            self.assertEqual(len(feats), 1)
            self.assertEqual(feats[0]["risk"], "HIGH")
        finally:
            os.remove(path)

    def test_hazard_point_in_polygon(self):
        # plot2 lies inside the HIGH landslide polygon (9.600..9.620, 76.960..76.990)
        self.assertEqual(self.plot2.geo_analysis.landslide_risk, "HIGH")
        self.assertEqual(self.plot1.geo_analysis.landslide_risk, "LOW")

    def test_demo_legal_check(self):
        self.assertEqual(check_demo_legal_status("Peermade", "21", "10/1")["status"], "CLEAR")
        self.assertEqual(check_demo_legal_status("Peermade", "21", "10/2")["status"], "DISPUTED")
        self.assertEqual(check_demo_legal_status("Peermade", "99", "999")["status"], "NOT_IN_DEMO_REGISTRY")

    def test_nearest_agent_heapq_and_rating_sort(self):
        AgentReview.objects.create(agent=self.agent2, user=self.buyer, rating=5)
        AgentReview.objects.create(agent=self.agent1, user=self.buyer, rating=3)

        by_dist = find_verified_agents(lat=9.5831, lng=76.9721, sort_by="distance", top_k=2)
        self.assertEqual(len(by_dist), 2)
        self.assertEqual(by_dist[0]["agent"].agent_id, self.agent1.agent_id)
        self.assertLess(by_dist[0]["distance_km"], haversine_km(9.5831, 76.9721, 9.569, 76.986))

        by_rating = find_verified_agents(lat=9.5831, lng=76.9721, sort_by="rating", top_k=2)
        self.assertEqual(by_rating[0]["agent"].agent_id, self.agent2.agent_id)

    def test_ml_kmeans_clustering_and_metadata(self):
        meta = train_plot_clusters(requested_k=2)
        self.assertTrue(meta["ok"])
        self.assertEqual(meta["k"], 2)
        self.assertIsNotNone(meta["silhouette_score"])
        self.assertTrue(PlotCluster.objects.exists())
        loaded = load_ml_metadata()
        self.assertEqual(loaded["n_samples"], 3)

    def test_rbac_and_ownership_and_protected_id_proof(self):
        # Pending agent cannot add plots
        self.client.force_login(self.pending_agent_user)
        resp = self.client.get(reverse("agent_add_plot"))
        self.assertEqual(resp.status_code, 302)

        # Buyer cannot access admin panel or another agent's ID proof
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 302)
        self.assertEqual(self.client.get(reverse("protected_id_proof", args=[self.agent1.agent_id])).status_code, 403)

        # Owning agent & admin CAN access ID proof
        self.client.force_login(self.agent_user_1)
        self.assertEqual(self.client.get(reverse("protected_id_proof", args=[self.agent1.agent_id])).status_code, 200)
        # Ownership check: agent1 cannot edit agent2's plot
        self.assertEqual(self.client.get(reverse("agent_edit_plot", args=[self.plot2.plot_id])).status_code, 404)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("protected_id_proof", args=[self.agent1.agent_id])).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 200)

    @patch("core.views.user_views.fetch_live_weather", return_value={"ok": True, "temperature_c": 21.5, "humidity_pct": 82, "wind_kmh": 8.4, "condition": "Partly cloudy"})
    def test_user_pages_and_pdf_report(self, _mock_weather):
        train_plot_clusters(requested_k=2)
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("home"), {"survey": "10/1"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("plot_detail", args=[self.plot1.plot_id])).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("compare_plots"), {"ids": [self.plot1.plot_id, self.plot2.plot_id]}).status_code,
            200,
        )
        self.assertEqual(self.client.get(reverse("find_agents"), {"lat": "9.583", "lng": "76.972"}).status_code, 200)

        pdf_resp = self.client.get(reverse("plot_pdf_report", args=[self.plot1.plot_id]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF"))
