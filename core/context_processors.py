"""Template context processors for shared pilot configuration and disclaimers."""
from django.conf import settings
from core.constants import DEMO_LEGAL_DISCLAIMER, SUITABILITY_DISCLAIMER


def geobuild_globals(request):
    return {
        "PILOT_DISTRICT": settings.PILOT_DISTRICT,
        "PILOT_TALUK": settings.PILOT_TALUK,
        "PILOT_VILLAGE": settings.PILOT_VILLAGE,
        "PILOT_PLACE": settings.PILOT_PLACE,
        "KUTTIKKANAM_CENTER": settings.KUTTIKKANAM_CENTER,
        "KUTTIKKANAM_BOUNDS": settings.KUTTIKKANAM_BOUNDS,
        "ENTE_BHOOMI_URL": settings.ENTE_BHOOMI_URL,
        "SUITABILITY_DISCLAIMER": SUITABILITY_DISCLAIMER,
        "DEMO_LEGAL_DISCLAIMER": DEMO_LEGAL_DISCLAIMER,
    }
