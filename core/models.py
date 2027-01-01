"""All 13 normalized (3NF) MySQL models for GeoBuild.

Note on read-optimization caching:
`PlotGeoAnalysis.suitability_scores` (JSONField), `landslide_risk`, and `flood_risk`
are intentional read-through caches synced from the normalized relationship tables
`PlotSuitabilityResult` and `PlotHazardCheck` to accelerate map filtering, plot
comparison, and ML feature extraction.
"""
from decimal import Decimal
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from core.constants import PILOT_VILLAGE
from core.validators import (
    validate_hazard_layer_file,
    validate_id_proof_file,
    validate_kuttikkanam_lat,
    validate_kuttikkanam_lng,
    validate_plot_image_file,
    validate_positive_decimal,
    validate_supporting_doc_file,
)


# 1. USER
class User(AbstractUser):
    ROLE_CHOICES = [
        ("ADMIN", "Admin"),
        ("AGENT", "Real Estate Agent / Agency"),
        ("USER", "General User (Buyer / Landowner)"),
    ]

    user_id = models.AutoField(primary_key=True)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="USER")
    phone = models.CharField(max_length=20, blank=True, default="")

    class Meta:
        db_table = "user"
        verbose_name = "User"
        verbose_name_plural = "Users"

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"

    @property
    def is_admin_role(self):
        return self.role == "ADMIN" or self.is_superuser

    @property
    def is_agent_role(self):
        return self.role == "AGENT"

    @property
    def is_verified_agent(self):
        if self.role != "AGENT":
            return False
        profile = getattr(self, "agent_profile", None)
        return profile is not None and profile.verification_status == "APPROVED"


# 2. AGENT_PROFILE
class AgentProfile(models.Model):
    VERIFICATION_STATUS_CHOICES = [
        ("PENDING", "Pending Review"),
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
        ("CORRECTION", "Correction Requested"),
    ]

    agent_id = models.AutoField(primary_key=True)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="agent_profile", db_column="user_id"
    )
    agency_name = models.CharField(max_length=150, null=True, blank=True)
    service_area_name = models.CharField(max_length=100, default="Kuttikkanam")
    service_lat = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[validate_kuttikkanam_lat]
    )
    service_lng = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[validate_kuttikkanam_lng]
    )
    id_proof = models.FileField(
        upload_to="id_proofs/", validators=[validate_id_proof_file]
    )
    verification_status = models.CharField(
        max_length=12, choices=VERIFICATION_STATUS_CHOICES, default="PENDING"
    )
    admin_remarks = models.TextField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "agent_profile"
        verbose_name = "Agent Profile"
        verbose_name_plural = "Agent Profiles"

    def __str__(self):
        name = self.agency_name or self.user.get_full_name() or self.user.username
        return f"{name} [{self.verification_status}]"

    @property
    def display_name(self):
        full = self.user.get_full_name()
        if self.agency_name and full:
            return f"{full} — {self.agency_name}"
        return self.agency_name or full or self.user.username


# 3. AGENT_REVIEW
class AgentReview(models.Model):
    review_id = models.AutoField(primary_key=True)
    agent = models.ForeignKey(
        AgentProfile, on_delete=models.CASCADE, related_name="reviews", db_column="agent_id"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="submitted_reviews", db_column="user_id"
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "agent_review"
        unique_together = ("agent", "user")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.agent.display_name} — {self.rating}/5 by {self.user.username}"


# 4. LAND_PLOT
class LandPlot(models.Model):
    WATER_CHOICES = [
        ("WELL", "Well Water"),
        ("PIPE", "Piped Water"),
        ("BOTH", "Well & Piped Water"),
        ("NONE", "None"),
    ]
    ELECTRICITY_CHOICES = [
        ("AVAILABLE", "Available On-Site"),
        ("NEARBY", "Nearby Connection"),
        ("NONE", "None"),
    ]
    STATUS_CHOICES = [
        ("PENDING", "Pending Approval"),
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
        ("CORRECTION", "Correction Requested"),
        ("SOLD", "Sold"),
        ("UNAVAILABLE", "Unavailable"),
    ]

    plot_id = models.AutoField(primary_key=True)
    agent = models.ForeignKey(
        AgentProfile, on_delete=models.CASCADE, related_name="plots", db_column="agent_id"
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    area_cents = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[validate_positive_decimal]
    )
    price_per_cent = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[validate_positive_decimal]
    )
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[validate_kuttikkanam_lat]
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, validators=[validate_kuttikkanam_lng]
    )
    village = models.CharField(max_length=100, default=PILOT_VILLAGE)
    block_number = models.CharField(max_length=30)
    survey_number = models.CharField(max_length=50)
    water_availability = models.CharField(max_length=10, choices=WATER_CHOICES, default="NONE")
    electricity_availability = models.CharField(
        max_length=12, choices=ELECTRICITY_CHOICES, default="NONE"
    )
    supporting_document = models.FileField(
        upload_to="supporting_docs/",
        null=True,
        blank=True,
        validators=[validate_supporting_doc_file],
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="PENDING")
    admin_remarks = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "land_plot"
        unique_together = ("village", "block_number", "survey_number")
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} (Blk {self.block_number} / Sy {self.survey_number})"

    @property
    def total_price(self):
        if self.area_cents is None or self.price_per_cent is None:
            return Decimal("0.00")
        return (self.area_cents * self.price_per_cent).quantize(Decimal("0.01"))

    @property
    def primary_image(self):
        img = self.images.filter(is_primary=True).first()
        return img or self.images.first()

    @property
    def demo_legal_record(self):
        return DemoLegalRecord.objects.filter(
            village__iexact=self.village.strip(),
            block_number__iexact=self.block_number.strip(),
            survey_number__iexact=self.survey_number.strip(),
        ).first()


# 5. PLOT_IMAGE
class PlotImage(models.Model):
    image_id = models.AutoField(primary_key=True)
    plot = models.ForeignKey(
        LandPlot, on_delete=models.CASCADE, related_name="images", db_column="plot_id"
    )
    image_path = models.ImageField(
        upload_to="plot_images/", validators=[validate_plot_image_file]
    )
    is_primary = models.BooleanField(default=False)

    class Meta:
        db_table = "plot_image"
        ordering = ["-is_primary", "image_id"]

    def __str__(self):
        return f"Image {self.image_id} for Plot #{self.plot_id}"


# 6. DEMO_LEGAL_RECORD
class DemoLegalRecord(models.Model):
    record_id = models.AutoField(primary_key=True)
    village = models.CharField(max_length=100, default=PILOT_VILLAGE)
    block_number = models.CharField(max_length=30)
    survey_number = models.CharField(max_length=50)
    has_active_case = models.BooleanField(default=False)
    case_details = models.CharField(max_length=255, blank=True, default="No active case in demo registry.")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "demo_legal_record"
        unique_together = ("village", "block_number", "survey_number")
        ordering = ["village", "block_number", "survey_number"]

    def __str__(self):
        flag = "DISPUTED" if self.has_active_case else "CLEAR"
        return f"{self.village} Blk {self.block_number} / Sy {self.survey_number} [{flag}]"


# 7. PLOT_CLUSTER
class PlotCluster(models.Model):
    cluster_id = models.IntegerField(primary_key=True)
    cluster_name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "plot_cluster"
        ordering = ["cluster_id"]

    def __str__(self):
        return f"Cluster {self.cluster_id}: {self.cluster_name}"


# 8. PLOT_GEO_ANALYSIS
class PlotGeoAnalysis(models.Model):
    ROAD_CHOICES = [
        ("HIGHWAY", "Highway"),
        ("MAIN_ROAD", "Main Road"),
        ("LOCAL_ROAD", "Local Road"),
        ("TRACK", "Track / Unpaved"),
        ("NONE", "None Found"),
    ]
    RISK_CHOICES = [
        ("LOW", "Low"),
        ("MODERATE", "Moderate"),
        ("HIGH", "High"),
        ("UNKNOWN", "Unknown"),
    ]

    analysis_id = models.AutoField(primary_key=True)
    plot = models.OneToOneField(
        LandPlot, on_delete=models.CASCADE, related_name="geo_analysis", db_column="plot_id"
    )
    cluster = models.ForeignKey(
        PlotCluster,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analyses",
        db_column="cluster_id",
    )
    elevation_m = models.FloatField(null=True, blank=True)
    slope_deg = models.FloatField(null=True, blank=True)
    annual_rainfall_mm = models.FloatField(null=True, blank=True)
    nearest_road_type = models.CharField(max_length=12, choices=ROAD_CHOICES, default="NONE")
    nearest_road_dist_m = models.FloatField(null=True, blank=True)
    nearest_river_dist_m = models.FloatField(null=True, blank=True)
    nearest_town_dist_km = models.FloatField(null=True, blank=True)
    landslide_risk = models.CharField(max_length=10, choices=RISK_CHOICES, default="UNKNOWN")
    flood_risk = models.CharField(max_length=10, choices=RISK_CHOICES, default="UNKNOWN")
    soil_type = models.CharField(
        max_length=100, default="Forest Loam / Lateritic Loam (Kuttikkanam Default)"
    )
    # Read-optimized JSON caches
    climate_summary = models.JSONField(default=dict, blank=True)
    nearby_facilities = models.JSONField(default=list, blank=True)
    suitability_scores = models.JSONField(default=dict, blank=True)
    analyzed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plot_geo_analysis"
        verbose_name = "Plot Geo Analysis"
        verbose_name_plural = "Plot Geo Analyses"

    def __str__(self):
        return f"Analysis for Plot #{self.plot_id}"


# 9. HAZARD_LAYER
class HazardLayer(models.Model):
    LAYER_TYPE_CHOICES = [
        ("LANDSLIDE", "Landslide Susceptibility"),
        ("FLOOD", "Flood Susceptibility"),
    ]

    layer_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=150)
    layer_type = models.CharField(max_length=12, choices=LAYER_TYPE_CHOICES)
    geojson_file = models.FileField(
        upload_to="hazard_layers/", validators=[validate_hazard_layer_file]
    )
    is_active = models.BooleanField(default=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "hazard_layer"
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.name} ({self.layer_type}) [{'Active' if self.is_active else 'Inactive'}]"


# 10. PLOT_HAZARD_CHECK
class PlotHazardCheck(models.Model):
    RISK_CHOICES = [
        ("LOW", "Low"),
        ("MODERATE", "Moderate"),
        ("HIGH", "High"),
        ("UNKNOWN", "Unknown"),
    ]

    analysis = models.ForeignKey(
        PlotGeoAnalysis,
        on_delete=models.CASCADE,
        related_name="hazard_checks",
        db_column="analysis_id",
    )
    layer = models.ForeignKey(
        HazardLayer,
        on_delete=models.CASCADE,
        related_name="plot_checks",
        db_column="layer_id",
    )
    detected_risk_level = models.CharField(max_length=10, choices=RISK_CHOICES, default="LOW")
    checked_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plot_hazard_check"
        unique_together = ("analysis", "layer")

    def __str__(self):
        return f"Plot #{self.analysis.plot_id} vs {self.layer.name}: {self.detected_risk_level}"


# 11. SUITABILITY_RULE
class SuitabilityRule(models.Model):
    CATEGORY_CHOICES = [
        ("RESIDENTIAL", "Residential"),
        ("COMMERCIAL", "Commercial / Market"),
        ("HOSPITAL", "Hospital / Healthcare"),
        ("OFFICE", "Office / Institutional"),
        ("AGRICULTURE", "Agriculture / Plantation"),
    ]
    RISK_CHOICES = [
        ("LOW", "Low"),
        ("MODERATE", "Moderate"),
        ("HIGH", "High"),
    ]

    rule_id = models.AutoField(primary_key=True)
    category = models.CharField(max_length=15, choices=CATEGORY_CHOICES, unique=True)
    reference_guideline = models.CharField(max_length=255)
    max_slope_deg = models.FloatField(validators=[MinValueValidator(1), MaxValueValidator(60)])
    min_river_dist_m = models.FloatField(validators=[MinValueValidator(0)])
    allowed_road_types = models.JSONField(default=list)
    max_allowed_landslide_risk = models.CharField(max_length=10, choices=RISK_CHOICES, default="MODERATE")
    require_water = models.BooleanField(default=True)
    require_electricity = models.BooleanField(default=True)
    scoring_weights = models.JSONField(default=dict)

    class Meta:
        db_table = "suitability_rule"
        ordering = ["rule_id"]

    def clean(self):
        super().clean()
        if not isinstance(self.scoring_weights, dict) or not self.scoring_weights:
            raise ValidationError({"scoring_weights": "Scoring weights must be a non-empty JSON object."})
        try:
            total = sum(float(v) for v in self.scoring_weights.values())
        except (TypeError, ValueError):
            raise ValidationError({"scoring_weights": "All scoring weights must be numeric."})
        if abs(total - 100.0) > 0.01:
            raise ValidationError(
                {"scoring_weights": f"Scoring weights must sum to 100 (currently {total:.2f})."}
            )
        if not isinstance(self.allowed_road_types, list) or not self.allowed_road_types:
            raise ValidationError({"allowed_road_types": "Select at least one allowed road type."})

    def __str__(self):
        return f"{self.get_category_display()} Rule"


# 12. PLOT_SUITABILITY_RESULT
class PlotSuitabilityResult(models.Model):
    RATING_CHOICES = [
        ("PASS", "Pass"),
        ("WARNING", "Warning"),
        ("FAIL", "Fail"),
    ]

    analysis = models.ForeignKey(
        PlotGeoAnalysis,
        on_delete=models.CASCADE,
        related_name="suitability_results",
        db_column="analysis_id",
    )
    rule = models.ForeignKey(
        SuitabilityRule,
        on_delete=models.CASCADE,
        related_name="plot_results",
        db_column="rule_id",
    )
    score = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    rating = models.CharField(max_length=10, choices=RATING_CHOICES)
    evaluated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "plot_suitability_result"
        unique_together = ("analysis", "rule")
        ordering = ["-score"]

    def __str__(self):
        return f"Plot #{self.analysis.plot_id} — {self.rule.category}: {self.score:.1f} ({self.rating})"


# 13. ENQUIRY
class Enquiry(models.Model):
    TYPE_CHOICES = [
        ("BUY_INQUIRY", "Buyer Plot Enquiry"),
        ("LIST_LAND_REQUEST", "Landowner Listing Request"),
    ]

    enquiry_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="sent_enquiries", db_column="user_id"
    )
    agent = models.ForeignKey(
        AgentProfile, on_delete=models.CASCADE, related_name="received_enquiries", db_column="agent_id"
    )
    plot = models.ForeignKey(
        LandPlot,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="enquiries",
        db_column="plot_id",
    )
    enquiry_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    message = models.TextField()
    reply = models.TextField(null=True, blank=True)
    replied_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "enquiry"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_enquiry_type_display()} from {self.user.username} to {self.agent.display_name}"
