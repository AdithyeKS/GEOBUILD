"""Simulated Demo Legal Registry checker (paired with external Ente Bhoomi link)."""
from core.models import DemoLegalRecord


def check_demo_legal_status(village, block_number, survey_number):
    """Return structured status dict from local DEMO_LEGAL_RECORD table."""
    record = DemoLegalRecord.objects.filter(
        village__iexact=str(village).strip(),
        block_number__iexact=str(block_number).strip(),
        survey_number__iexact=str(survey_number).strip(),
    ).first()

    if record is None:
        return {
            "found": False,
            "status": "NOT_IN_DEMO_REGISTRY",
            "label": "Not Listed in Demo Registry",
            "badge": "secondary",
            "has_active_case": False,
            "details": (
                "No sample record found for this Block/Survey number in the simulated "
                "Demo Registry. Please verify on Ente Bhoomi."
            ),
            "record": None,
        }

    if record.has_active_case:
        return {
            "found": True,
            "status": "DISPUTED",
            "label": "Disputed / Active Case (Demo)",
            "badge": "danger",
            "has_active_case": True,
            "details": record.case_details or "Active dispute flagged in Demo Registry.",
            "record": record,
        }

    return {
        "found": True,
        "status": "CLEAR",
        "label": "Clear Title (Demo Registry)",
        "badge": "success",
        "has_active_case": False,
        "details": record.case_details or "No active dispute in simulated Demo Registry.",
        "record": record,
    }
