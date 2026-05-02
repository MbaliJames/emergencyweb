"""
routes/responders.py
---------------------
Admin responder monitoring endpoints.

GET  /api/v1/responders              → list all responders with live status
GET  /api/v1/responders/<id>/location → last known GPS for one responder
"""

from flask import Blueprint, request, jsonify
from middleware.auth import require_role
from models.db import get_all_responders, get_responder_location

responders_bp = Blueprint("responders", __name__)

VALID_STATUSES = {"available", "en-route", "on-scene", "offline"}


# ---------------------------------------------------------------------------
# GET /api/v1/responders
# ---------------------------------------------------------------------------

@responders_bp.route("/", methods=["GET"])
@require_role("admin")
def list_responders():
    """
    Query params (optional):
        status → available | en-route | on-scene | offline
    Returns all responders with their current status and GPS coordinates.
    Used to populate the live map and the Responders tab.
    """
    status = request.args.get("status")

    if status and status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"}), 400

    responders = get_all_responders(status=status)
    return jsonify({"responders": responders, "total": len(responders)}), 200


# ---------------------------------------------------------------------------
# GET /api/v1/responders/<id>/location
# ---------------------------------------------------------------------------

@responders_bp.route("/<responder_id>/location", methods=["GET"])
@require_role("admin")
def responder_location(responder_id):
    """
    Returns the last known GPS position for a single responder.
    SWAP: queries the LOCATION_TRACKS table (most recent row for that user).
    Offline responders return null lat/lng.
    """
    location = get_responder_location(responder_id)
    if not location:
        return jsonify({"error": "Responder not found"}), 404

    return jsonify(location), 200
