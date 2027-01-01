"""Server-side validation helpers for coordinates, uploads, and weights."""
import os
from decimal import Decimal
from django.core.exceptions import ValidationError
from core.constants import (
    KUTTIKKANAM_MAX_LAT,
    KUTTIKKANAM_MAX_LNG,
    KUTTIKKANAM_MIN_LAT,
    KUTTIKKANAM_MIN_LNG,
)

ALLOWED_ID_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_HAZARD_EXTENSIONS = {".geojson", ".json", ".kml"}


def validate_kuttikkanam_lat(value):
    val = float(value)
    if not (KUTTIKKANAM_MIN_LAT <= val <= KUTTIKKANAM_MAX_LAT):
        raise ValidationError(
            f"Latitude must be within the Kuttikkanam pilot bounds "
            f"({KUTTIKKANAM_MIN_LAT:.4f} to {KUTTIKKANAM_MAX_LAT:.4f})."
        )


def validate_kuttikkanam_lng(value):
    val = float(value)
    if not (KUTTIKKANAM_MIN_LNG <= val <= KUTTIKKANAM_MAX_LNG):
        raise ValidationError(
            f"Longitude must be within the Kuttikkanam pilot bounds "
            f"({KUTTIKKANAM_MIN_LNG:.4f} to {KUTTIKKANAM_MAX_LNG:.4f})."
        )


def _validate_file(file_obj, allowed_exts, max_mb):
    ext = os.path.splitext(file_obj.name)[1].lower()
    if ext not in allowed_exts:
        raise ValidationError(
            f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."
        )
    if file_obj.size > max_mb * 1024 * 1024:
        raise ValidationError(f"File size must not exceed {max_mb} MB.")


def validate_id_proof_file(file_obj):
    _validate_file(file_obj, ALLOWED_ID_EXTENSIONS, 5)


def validate_supporting_doc_file(file_obj):
    _validate_file(file_obj, ALLOWED_DOC_EXTENSIONS, 10)


def validate_plot_image_file(file_obj):
    _validate_file(file_obj, ALLOWED_IMAGE_EXTENSIONS, 5)


def validate_hazard_layer_file(file_obj):
    _validate_file(file_obj, ALLOWED_HAZARD_EXTENSIONS, 10)


def validate_positive_decimal(value):
    if value is None or Decimal(str(value)) <= 0:
        raise ValidationError("Value must be greater than zero.")
