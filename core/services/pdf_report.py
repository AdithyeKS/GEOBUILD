"""Downloadable Preliminary Suitability PDF report generator using xhtml2pdf."""
from io import BytesIO
from django.template.loader import render_to_string
from xhtml2pdf import pisa


def generate_plot_pdf_bytes(context):
    """Render HTML template to PDF bytes via xhtml2pdf."""
    html = render_to_string("user/plot_report_pdf.html", context)
    buf = BytesIO()
    status = pisa.CreatePDF(src=html, dest=buf, encoding="utf-8")
    if status.err:
        raise RuntimeError("Failed to generate PDF report.")
    return buf.getvalue()
