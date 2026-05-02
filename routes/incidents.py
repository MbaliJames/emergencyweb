"""
routes/incidents.py
--------------------
Admin incident management endpoints.

POST   /api/v1/incidents                   → create incident + AI risk score
GET    /api/v1/incidents                   → list all (filterable)
GET    /api/v1/incidents/<id>              → single incident + AI summary + audit log
PATCH  /api/v1/incidents/<id>/priority     → override AI risk score
PATCH  /api/v1/incidents/<id>/assign       → reassign responder
PATCH  /api/v1/incidents/<id>/status       → manually change status
"""

from flask import Blueprint, request, jsonify, g
from middleware.auth import require_role
from models.db import (
    get_all_incidents,
    get_incident_by_id,
    update_incident_priority,
    assign_responder_to_incident,
    update_incident_status,
    create_incident,
)
from services.ai_risk    import score_incident
from services.ai_reports import summarise_incident

incidents_bp = Blueprint("incidents", __name__)

VALID_STATUSES = {"open", "assigned", "resolved", "closed"}


# ---------------------------------------------------------------------------
# POST /api/v1/incidents  — create incident + auto AI risk score
# ---------------------------------------------------------------------------

@incidents_bp.route("/", methods=["POST"])
@require_role("responder")
def create_new_incident():
    """
    Body (required): type, location, zone
    Body (optional): description, crowd_density, historical_count, time

    Flow:
      1. Validate required fields
      2. Call Claude to score the incident (priority 1-5 + reasoning)
      3. Persist incident with AI-assigned priority
      4. Return full incident including AI score metadata
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400

    required = ["type", "location", "zone"]
    missing  = [f for f in required if not data.get(f)]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    ai_result = score_incident({
        "type":             data["type"],
        "location":         data["location"],
        "zone":             data["zone"],
        "time":             data.get("time", "unknown"),
        "description":      data.get("description", ""),
        "crowd_density":    data.get("crowd_density", "unknown"),
        "historical_count": data.get("historical_count", "unknown"),
    })

    incident = create_incident(
        incident_type=data["type"],
        location=data["location"],
        zone=data["zone"],
        description=data.get("description", ""),
        priority=ai_result["priority"],
        created_by=g.current_user["sub"],
        ai_meta=ai_result,
    )

    return jsonify({
        "message":  "Incident created",
        "incident": incident,
        "ai_score": ai_result,
    }), 201


# ---------------------------------------------------------------------------
# GET /api/v1/incidents
# ---------------------------------------------------------------------------

@incidents_bp.route("/", methods=["GET"])
@require_role("admin")
def list_incidents():
    """
    Query params (all optional):
        status   → open | assigned | resolved | closed
        zone     → Zone A | Zone B | ...
        priority → 1-5
    """
    status   = request.args.get("status")
    zone     = request.args.get("zone")
    priority = request.args.get("priority")

    # Validate status if provided
    if status and status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"}), 400

    # Validate priority if provided
    if priority:
        if not priority.isdigit() or int(priority) not in range(1, 6):
            return jsonify({"error": "Priority must be an integer between 1 and 5"}), 400

    incidents = get_all_incidents(status=status, zone=zone, priority=priority)
    return jsonify({"incidents": incidents, "total": len(incidents)}), 200


# ---------------------------------------------------------------------------
# GET /api/v1/incidents/<id>
# ---------------------------------------------------------------------------

@incidents_bp.route("/<incident_id>", methods=["GET"])
@require_role("admin")
def get_incident(incident_id):
    """
    Returns full incident data + AI-generated operational summary.
    The summary is generated fresh on each request so it reflects
    the latest status and audit log entries.
    """
    incident = get_incident_by_id(incident_id)
    if not incident:
        return jsonify({"error": "Incident not found"}), 404

    # Generate AI summary (gracefully falls back if API unavailable)
    ai_summary = summarise_incident(incident)

    return jsonify({**incident, "ai_summary": ai_summary}), 200


# ---------------------------------------------------------------------------
# PATCH /api/v1/incidents/<id>/priority
# ---------------------------------------------------------------------------

@incidents_bp.route("/<incident_id>/priority", methods=["PATCH"])
@require_role("admin")
def override_priority(incident_id):
    """
    Body: { "priority": 1-5, "reason": "string" }
    Overrides the AI-assigned risk score. Action is appended to audit log.
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "Request body required"}), 400

    priority = data.get("priority")
    reason   = data.get("reason", "Manual override by admin")

    if priority is None or not isinstance(priority, int) or priority not in range(1, 6):
        return jsonify({"error": "priority must be an integer between 1 and 5"}), 400

    updated = update_incident_priority(
        incident_id,
        new_priority=priority,
        reason=reason,
        admin_id=g.current_user["sub"],
    )
    if not updated:
        return jsonify({"error": "Incident not found"}), 404

    return jsonify({"message": "Priority updated", "incident": updated}), 200


# ---------------------------------------------------------------------------
# PATCH /api/v1/incidents/<id>/assign
# ---------------------------------------------------------------------------

@incidents_bp.route("/<incident_id>/assign", methods=["PATCH"])
@require_role("admin")
def assign_responder(incident_id):
    """
    Body: { "responderId": "R001" }
    Assigns (or reassigns) a responder to an incident.
    Returns 409 if the responder is offline.
    """
    data = request.get_json()
    if not data or "responderId" not in data:
        return jsonify({"error": "responderId is required"}), 400

    updated, error = assign_responder_to_incident(
        incident_id,
        responder_id=data["responderId"],
        admin_id=g.current_user["sub"],
    )
    if error:
        if "not found" in error:
            return jsonify({"error": error}), 404
        if "offline" in error:
            return jsonify({"error": error}), 409

    return jsonify({"message": "Responder assigned", "incident": updated}), 200


# ---------------------------------------------------------------------------
# PATCH /api/v1/incidents/<id>/status
# ---------------------------------------------------------------------------

@incidents_bp.route("/<incident_id>/status", methods=["PATCH"])
@require_role("admin")
def change_status(incident_id):
    """
    Body: { "status": "open" | "assigned" | "resolved" | "closed" }
    Allows admin to manually move an incident through its lifecycle.
    """
    data = request.get_json()
    if not data or "status" not in data:
        return jsonify({"error": "status is required"}), 400

    new_status = data["status"]
    if new_status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"}), 400

    updated = update_incident_status(
        incident_id,
        new_status=new_status,
        admin_id=g.current_user["sub"],
    )
    if not updated:
        return jsonify({"error": "Incident not found"}), 404

    return jsonify({"message": "Status updated", "incident": updated}), 200
