"""
routes/users.py
----------------
Admin user management endpoints.

GET     /api/v1/users           → list all users (filterable by role)
GET     /api/v1/users/<id>      → single user profile
PATCH   /api/v1/users/<id>/role   → promote / change role
PATCH   /api/v1/users/<id>/status → suspend or reactivate
DELETE  /api/v1/users/<id>      → permanently delete account
"""

from flask import Blueprint, request, jsonify, g
from middleware.auth import require_role
from models.db import (
    get_all_users,
    get_user_by_id,
    update_user_role,
    update_user_status,
    delete_user,
)

users_bp = Blueprint("users", __name__)

VALID_ROLES    = {"citizen", "responder", "admin"}
VALID_STATUSES = {"active", "suspended"}


# ---------------------------------------------------------------------------
# GET /api/v1/users
# ---------------------------------------------------------------------------

@users_bp.route("/", methods=["GET"])
@require_role("admin")
def list_users():
    """
    Query params (optional):
        role → citizen | responder | admin
    """
    role = request.args.get("role")
    if role and role not in VALID_ROLES:
        return jsonify({"error": f"Invalid role. Must be one of: {', '.join(VALID_ROLES)}"}), 400

    users = get_all_users(role=role)
    return jsonify({"users": users, "total": len(users)}), 200


# ---------------------------------------------------------------------------
# GET /api/v1/users/<id>
# ---------------------------------------------------------------------------

@users_bp.route("/<user_id>", methods=["GET"])
@require_role("admin")
def get_user(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user), 200


# ---------------------------------------------------------------------------
# PATCH /api/v1/users/<id>/role
# ---------------------------------------------------------------------------

@users_bp.route("/<user_id>/role", methods=["PATCH"])
@require_role("admin")
def change_role(user_id):
    """
    Body: { "role": "citizen" | "responder" | "admin" }

    Guard: prevents an admin from accidentally demoting themselves.
    """
    data = request.get_json()
    if not data or "role" not in data:
        return jsonify({"error": "role is required"}), 400

    new_role = data["role"]
    if new_role not in VALID_ROLES:
        return jsonify({"error": f"Invalid role. Must be one of: {', '.join(VALID_ROLES)}"}), 400

    # Prevent self-demotion
    if user_id == g.current_user["sub"] and new_role != "admin":
        return jsonify({"error": "Admins cannot demote themselves"}), 403

    updated = update_user_role(user_id, new_role)
    if not updated:
        return jsonify({"error": "User not found"}), 404

    return jsonify({"message": "Role updated", "user": updated}), 200


# ---------------------------------------------------------------------------
# PATCH /api/v1/users/<id>/status
# ---------------------------------------------------------------------------

@users_bp.route("/<user_id>/status", methods=["PATCH"])
@require_role("admin")
def change_status(user_id):
    """
    Body: { "status": "active" | "suspended" }

    Guard: prevents an admin from suspending themselves.
    """
    data = request.get_json()
    if not data or "status" not in data:
        return jsonify({"error": "status is required"}), 400

    new_status = data["status"]
    if new_status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"}), 400

    # Prevent self-suspension
    if user_id == g.current_user["sub"] and new_status == "suspended":
        return jsonify({"error": "Admins cannot suspend themselves"}), 403

    updated = update_user_status(user_id, new_status)
    if not updated:
        return jsonify({"error": "User not found"}), 404

    return jsonify({"message": "User status updated", "user": updated}), 200


# ---------------------------------------------------------------------------
# DELETE /api/v1/users/<id>
# ---------------------------------------------------------------------------

@users_bp.route("/<user_id>", methods=["DELETE"])
@require_role("admin")
def remove_user(user_id):
    """
    Permanently deletes a user account.
    Guard: an admin cannot delete their own account.
    """
    if user_id == g.current_user["sub"]:
        return jsonify({"error": "Admins cannot delete their own account"}), 403

    success = delete_user(user_id)
    if not success:
        return jsonify({"error": "User not found"}), 404

    return jsonify({"message": f"User {user_id} deleted"}), 200
