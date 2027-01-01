"""Idempotent clean seed command for GeoBuild.

Seeds ONLY:
  1. Default Admin account (admin / Admin@12345 or env overrides)
  2. The 5 base KPBR 2019 / KSDMA SuitabilityRule records

No demo plots, demo agents, demo users, reviews, or enquiries are seeded.
"""
import os
from django.core.management.base import BaseCommand
from core.models import SuitabilityRule, User


class Command(BaseCommand):
    help = "Seed ONLY the default Admin account and 5 base KPBR 2019 / KSDMA SuitabilityRule records."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Seeding clean GeoBuild base configuration..."))

        # 1. Default Admin User
        admin_username = os.getenv("DEFAULT_ADMIN_USERNAME", "admin")
        admin_email = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@geobuild.local")
        admin_password = os.getenv("DEFAULT_ADMIN_PASSWORD", "Admin@12345")

        admin_user, created = User.objects.get_or_create(
            username=admin_username,
            defaults={
                "email": admin_email,
                "first_name": "System",
                "last_name": "Admin",
                "role": "ADMIN",
                "is_staff": True,
                "is_superuser": True,
                "phone": "",
            },
        )
        if created:
            admin_user.set_password(admin_password)
            admin_user.save()
            self.stdout.write(self.style.SUCCESS(f"Created default admin user: {admin_username}"))
        else:
            self.stdout.write(f"Admin user '{admin_username}' already exists (unchanged).")

        # 2. Five Base Suitability Rules (KPBR 2019 & KSDMA preliminary thresholds)
        rules_data = [
            {
                "category": "RESIDENTIAL",
                "reference_guideline": "KPBR 2019 (Residential Occupancy) & KSDMA Hill-Slope Guidelines",
                "max_slope_deg": 18.0,
                "min_river_dist_m": 25.0,
                "allowed_road_types": ["HIGHWAY", "MAIN_ROAD", "LOCAL_ROAD"],
                "max_allowed_landslide_risk": "MODERATE",
                "require_water": True,
                "require_electricity": True,
                "scoring_weights": {
                    "slope": 20,
                    "hazard": 25,
                    "road": 15,
                    "river": 10,
                    "utilities": 20,
                    "town_access": 10,
                },
            },
            {
                "category": "COMMERCIAL",
                "reference_guideline": "KPBR 2019 (Mercantile/Commercial) — Arterial Access Priority",
                "max_slope_deg": 12.0,
                "min_river_dist_m": 25.0,
                "allowed_road_types": ["HIGHWAY", "MAIN_ROAD"],
                "max_allowed_landslide_risk": "MODERATE",
                "require_water": True,
                "require_electricity": True,
                "scoring_weights": {
                    "slope": 15,
                    "hazard": 20,
                    "road": 25,
                    "river": 5,
                    "utilities": 15,
                    "town_access": 20,
                },
            },
            {
                "category": "HOSPITAL",
                "reference_guideline": "KPBR 2019 (Medical Occupancy) & Disaster-Resilient Siting",
                "max_slope_deg": 10.0,
                "min_river_dist_m": 50.0,
                "allowed_road_types": ["HIGHWAY", "MAIN_ROAD"],
                "max_allowed_landslide_risk": "LOW",
                "require_water": True,
                "require_electricity": True,
                "scoring_weights": {
                    "slope": 15,
                    "hazard": 30,
                    "road": 20,
                    "river": 10,
                    "utilities": 15,
                    "town_access": 10,
                },
            },
            {
                "category": "OFFICE",
                "reference_guideline": "KPBR 2019 (Business/Office Occupancy) — Balanced Access",
                "max_slope_deg": 14.0,
                "min_river_dist_m": 25.0,
                "allowed_road_types": ["HIGHWAY", "MAIN_ROAD", "LOCAL_ROAD"],
                "max_allowed_landslide_risk": "MODERATE",
                "require_water": True,
                "require_electricity": True,
                "scoring_weights": {
                    "slope": 15,
                    "hazard": 20,
                    "road": 20,
                    "river": 10,
                    "utilities": 20,
                    "town_access": 15,
                },
            },
            {
                "category": "AGRICULTURE",
                "reference_guideline": "Kuttikkanam High-Range Plantation & Watershed Guidelines",
                "max_slope_deg": 30.0,
                "min_river_dist_m": 10.0,
                "allowed_road_types": ["HIGHWAY", "MAIN_ROAD", "LOCAL_ROAD", "TRACK"],
                "max_allowed_landslide_risk": "HIGH",
                "require_water": True,
                "require_electricity": False,
                "scoring_weights": {
                    "slope": 15,
                    "hazard": 15,
                    "road": 15,
                    "river": 25,
                    "utilities": 20,
                    "town_access": 10,
                },
            },
        ]
        for rdata in rules_data:
            SuitabilityRule.objects.update_or_create(
                category=rdata["category"], defaults=rdata
            )
        self.stdout.write(self.style.SUCCESS("Seeded 5 base SuitabilityRule records."))
        self.stdout.write(
            self.style.SUCCESS("Clean base seed complete (0 demo plots, 0 demo agents, 0 demo users).")
        )
