"""
routes/reports.py
------------------
Admin analytics and report export endpoints.

GET  /api/v1/reports/summary    -> monthly KPI summary
GET  /api/v1/reports/hotspots   -> incident counts by zone
GET  /api/v1/reports/narrative  -> AI-generated full monthly report (Claude)
GET  /api/v1/reports/export     -> download PDF (AI-written body) or CSV
"""

import csv
import io
from flask import Blueprint, request, jsonify, Response
from middleware.auth import require_role
from models.db import get_monthly_summary, get_zone_hotspots, get_all_incidents
from services.ai_reports import generate_monthly_report

reports_bp = Blueprint("reports", __name__)


@reports_bp.route("/summary", methods=["GET"])
@require_role("admin")
def monthly_summary():
    """Monthly KPI summary. SWAP get_monthly_summary() with a real aggregation query."""
    summary = get_monthly_summary()
    return jsonify(summary), 200


@reports_bp.route("/hotspots", methods=["GET"])
@require_role("admin")
def zone_hotspots():
    """Incident counts grouped by zone, sorted highest first."""
    hotspots = get_zone_hotspots()
    return jsonify({"hotspots": hotspots}), 200


@reports_bp.route("/narrative", methods=["GET"])
@require_role("admin")
def ai_narrative():
    """
    AI-generated monthly report via Claude.
    Returns: { "report": "<plain text>", "source": "ai" | "fallback" }
    Covers: exec summary, KPIs, hotspot analysis, incident types, recommendations.
    """
    summary     = get_monthly_summary()
    hotspots    = get_zone_hotspots()
    incidents   = get_all_incidents()
    report_text = generate_monthly_report(summary, hotspots, incidents)
    source      = "fallback" if "AI report unavailable" in report_text else "ai"
    return jsonify({"report": report_text, "source": source}), 200


@reports_bp.route("/export", methods=["GET"])
@require_role("admin")
def export_report():
    """
    Query params:
        format -> pdf | csv  (required)
        month  -> YYYY-MM    (optional)

    CSV: structured spreadsheet with summary + hotspot rows.
    PDF: Claude-written narrative as the document body.
         SWAP: pipe body into ReportLab/WeasyPrint for a styled PDF.
    """
    fmt   = request.args.get("format", "").lower()
    month = request.args.get("month", "2026-04")

    if fmt not in ("pdf", "csv"):
        return jsonify({"error": "format must be 'pdf' or 'csv'"}), 400

    summary   = get_monthly_summary()
    hotspots  = get_zone_hotspots()
    incidents = get_all_incidents()

    if fmt == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["ERCA Monthly Report", month])
        writer.writerow([])
        writer.writerow(["== Summary =="])
        writer.writerow(["Metric", "Value"])
        for key, val in summary.items():
            writer.writerow([key.replace("_", " ").title(), val])
        writer.writerow([])
        writer.writerow(["== Zone Hotspots =="])
        writer.writerow(["Zone", "Incidents", "Responders"])
        for h in hotspots:
            writer.writerow([h["zone"], h["incident_count"], h["responder_count"]])
        csv_bytes = output.getvalue().encode("utf-8")
        return Response(
            csv_bytes,
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=erca_report_" + month + ".csv"},
        )

    # PDF — body powered by Claude, rendered by ReportLab
   # PDF — body powered by Claude, rendered by ReportLab
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.units import cm
    import io

    ai_text = generate_monthly_report(summary, hotspots, incidents)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    styles = getSampleStyleSheet()
    story = []

    # Title
    story.append(Paragraph(f"RapidGuard Monthly Report — {month}", styles["Title"]))
    story.append(Spacer(1, 0.5*cm))

    # Body — split on newlines to preserve section headers
    for line in ai_text.split("\n"):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 0.3*cm))
        elif line.isupper():
            story.append(Paragraph(line, styles["Heading2"]))
        else:
            story.append(Paragraph(line, styles["BodyText"]))

    doc.build(story)
    pdf_bytes = buffer.getvalue()

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=erca_report_{month}.pdf"},
    )


 