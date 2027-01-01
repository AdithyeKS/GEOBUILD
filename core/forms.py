"""Forms for Authentication, Agents, Land Plots, Reviews, Enquiries, and Admin tools."""
import json
import os
import tempfile
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from core.constants import KUTTIKKANAM_CENTER, PILOT_VILLAGE
from core.models import (
    AgentProfile,
    AgentReview,
    DemoLegalRecord,
    Enquiry,
    HazardLayer,
    LandPlot,
    SuitabilityRule,
    User,
)
from core.services.ksdma_hazard import validate_hazard_file


class StyledFormMixin:
    def _apply_bootstrap_classes(self):
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput,)):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, (forms.CheckboxSelectMultiple,)):
                continue
            elif isinstance(widget, (forms.Select,)):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class GeoBuildLoginForm(StyledFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class UserRegistrationForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(max_length=100, required=True)
    last_name = forms.CharField(max_length=100, required=False)
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=20, required=False)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = "USER"
        user.email = self.cleaned_data["email"].lower().strip()
        if commit:
            user.save()
        return user


class AgentRegistrationForm(StyledFormMixin, UserCreationForm):
    first_name = forms.CharField(max_length=100, required=True)
    last_name = forms.CharField(max_length=100, required=False)
    email = forms.EmailField(required=True)
    phone = forms.CharField(max_length=20, required=True)
    agency_name = forms.CharField(max_length=150, required=False, label="Agency Name (optional)")
    service_area_name = forms.CharField(max_length=100, initial="Kuttikkanam")
    service_lat = forms.DecimalField(
        max_digits=9,
        decimal_places=6,
        initial=KUTTIKKANAM_CENTER[0],
        widget=forms.NumberInput(attrs={"step": "0.000001"}),
    )
    service_lng = forms.DecimalField(
        max_digits=9,
        decimal_places=6,
        initial=KUTTIKKANAM_CENTER[1],
        widget=forms.NumberInput(attrs={"step": "0.000001"}),
    )
    id_proof = forms.FileField(
        required=True,
        help_text="Upload ID proof (.pdf, .jpg, .png; max 5 MB). Protected & admin-only.",
    )

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean(self):
        cleaned = super().clean()
        # Validate agent profile fields using model validators before creating user
        if cleaned.get("service_lat") is not None and cleaned.get("service_lng") is not None and cleaned.get("id_proof"):
            temp_profile = AgentProfile(
                agency_name=cleaned.get("agency_name") or None,
                service_area_name=cleaned.get("service_area_name") or "Kuttikkanam",
                service_lat=cleaned["service_lat"],
                service_lng=cleaned["service_lng"],
                id_proof=cleaned["id_proof"],
            )
            temp_profile.full_clean(exclude=["user"])
        return cleaned


class AgentProfileUpdateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = AgentProfile
        fields = ("agency_name", "service_area_name", "service_lat", "service_lng", "id_proof")
        widgets = {
            "service_lat": forms.NumberInput(attrs={"step": "0.000001"}),
            "service_lng": forms.NumberInput(attrs={"step": "0.000001"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_proof"].required = False
        self._apply_bootstrap_classes()


class UserProfileForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class LandPlotForm(StyledFormMixin, forms.ModelForm):
    soil_type_override = forms.CharField(
        max_length=100,
        required=False,
        label="Soil Type Override (Optional)",
        help_text="Leave blank to use automatic Kuttikkanam zone-based soil lookup.",
    )

    class Meta:
        model = LandPlot
        fields = (
            "title",
            "description",
            "area_cents",
            "price_per_cent",
            "latitude",
            "longitude",
            "village",
            "block_number",
            "survey_number",
            "water_availability",
            "electricity_availability",
            "supporting_document",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "latitude": forms.NumberInput(attrs={"step": "0.000001"}),
            "longitude": forms.NumberInput(attrs={"step": "0.000001"}),
            "area_cents": forms.NumberInput(attrs={"step": "0.01"}),
            "price_per_cent": forms.NumberInput(attrs={"step": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["village"].initial = PILOT_VILLAGE
        self.fields["latitude"].initial = KUTTIKKANAM_CENTER[0]
        self.fields["longitude"].initial = KUTTIKKANAM_CENTER[1]
        self.fields["block_number"].widget.attrs.setdefault("placeholder", "e.g., 21")
        self.fields["survey_number"].widget.attrs.setdefault("placeholder", "e.g., 145/2A")
        self._apply_bootstrap_classes()

    def clean_block_number(self):
        return self.cleaned_data["block_number"].strip()

    def clean_survey_number(self):
        return self.cleaned_data["survey_number"].strip()

    def clean_village(self):
        return self.cleaned_data["village"].strip() or PILOT_VILLAGE


class EnquiryForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Enquiry
        fields = ("message",)
        widgets = {
            "message": forms.Textarea(
                attrs={"rows": 3, "placeholder": "Write your enquiry or land details here..."}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class EnquiryReplyForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Enquiry
        fields = ("reply",)
        widgets = {
            "reply": forms.Textarea(attrs={"rows": 3, "placeholder": "Type your reply..."})
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class AgentReviewForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = AgentReview
        fields = ("rating", "comment")
        widgets = {
            "rating": forms.Select(
                choices=[(5, "5 ★ — Excellent"), (4, "4 ★ — Very Good"), (3, "3 ★ — Good"), (2, "2 ★ — Fair"), (1, "1 ★ — Poor")]
            ),
            "comment": forms.Textarea(attrs={"rows": 3, "placeholder": "Share your experience..."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()


class HazardLayerForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = HazardLayer
        fields = ("name", "layer_type", "geojson_file", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()

    def clean_geojson_file(self):
        upload = self.cleaned_data["geojson_file"]
        ext = os.path.splitext(upload.name)[1].lower()
        # Validate geometry syntax before saving
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            for chunk in upload.chunks():
                tmp.write(chunk)
            tmp_path = tmp.name
        try:
            validate_hazard_file(tmp_path)
        except Exception as exc:
            raise forms.ValidationError(f"Invalid hazard file: {exc}")
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            upload.seek(0)
        return upload


class DemoLegalRecordForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = DemoLegalRecord
        fields = ("village", "block_number", "survey_number", "has_active_case", "case_details")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["village"].initial = PILOT_VILLAGE
        self._apply_bootstrap_classes()


class SuitabilityRuleForm(StyledFormMixin, forms.ModelForm):
    ROAD_TYPE_CHOICES = [
        ("HIGHWAY", "Highway"),
        ("MAIN_ROAD", "Main Road"),
        ("LOCAL_ROAD", "Local Road"),
        ("TRACK", "Track / Unpaved"),
    ]
    allowed_road_types_choice = forms.MultipleChoiceField(
        choices=ROAD_TYPE_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        label="Allowed Road Types",
    )
    scoring_weights_json = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5, "class": "form-control font-monospace"}),
        label="Scoring Weights (JSON summing to 100)",
        help_text='Keys: slope, hazard, road, river, utilities, town_access',
    )

    class Meta:
        model = SuitabilityRule
        fields = (
            "reference_guideline",
            "max_slope_deg",
            "min_river_dist_m",
            "max_allowed_landslide_risk",
            "require_water",
            "require_electricity",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["allowed_road_types_choice"].initial = self.instance.allowed_road_types
            self.fields["scoring_weights_json"].initial = json.dumps(
                self.instance.scoring_weights, indent=2
            )
        self._apply_bootstrap_classes()

    def clean(self):
        cleaned = super().clean()
        raw_weights = cleaned.get("scoring_weights_json", "")
        try:
            weights = json.loads(raw_weights)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError({"scoring_weights_json": f"Invalid JSON: {exc}"})

        if not isinstance(weights, dict):
            raise forms.ValidationError({"scoring_weights_json": "Weights must be a JSON object."})

        try:
            total = sum(float(v) for v in weights.values())
        except (TypeError, ValueError):
            raise forms.ValidationError({"scoring_weights_json": "All weight values must be numeric."})

        if abs(total - 100.0) > 0.01:
            raise forms.ValidationError(
                {"scoring_weights_json": f"Scoring weights must sum to 100 (got {total:.2f})."}
            )

        cleaned["parsed_weights"] = weights
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.allowed_road_types = self.cleaned_data["allowed_road_types_choice"]
        instance.scoring_weights = self.cleaned_data["parsed_weights"]
        if commit:
            instance.save()
        return instance


class AdminReviewActionForm(StyledFormMixin, forms.Form):
    STATUS_CHOICES = [
        ("APPROVED", "Approve"),
        ("CORRECTION", "Request Correction"),
        ("REJECTED", "Reject"),
    ]
    status = forms.ChoiceField(choices=STATUS_CHOICES)
    admin_remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Optional remarks / correction instructions..."}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap_classes()
