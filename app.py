"""
app.py — RapidGuard + Live Location  (merged, single server)
------------------------------------------------------------
Runs on port 5001.  One terminal, one process.

Endpoints served:
  GET  /               → live location dashboard (dashboard.html)
  GET  /admin          → RapidGuard admin dashboard
  GET  /health         → quick health-check
  GET  /locations      → all active user locations  (REST)
  POST /locations/<id> → push a location update     (REST)
  DEL  /locations/<id> → remove a user              (REST)
  GET  /incidents      → live incidents              (REST, no-auth)
  POST /incidents      → create live incident        (REST, no-auth)
  PATCH/incidents/<id> → update live incident        (REST, no-auth)
  ...
  GET  /api/v1/incidents    → RapidGuard admin incidents (JWT-protected)
  GET  /api/v1/responders   → responder management
  GET  /api/v1/users        → user management
  GET  /api/v1/reports/...  → analytics & AI reports

SocketIO events (room='live'):
  locations_update   → broadcast when any location changes
  new_incident       → broadcast when a live incident is created
  incident_updated   → broadcast when a live incident is patched
  incidents_update   → sent on connect (full snapshot)
"""

from gevent import monkey
monkey.patch_all()

from flask import Flask, request, jsonify, send_from_directory
from flask_socketio import SocketIO, emit
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, send_from_directory
from flask_cors import CORS
from datetime import datetime
import uuid

# RapidGuard modules
from routes.incidents  import incidents_bp
from routes.incidents import incidents_bp
from routes.responders import responders_bp
from routes.users      import users_bp
from routes.reports    import reports_bp

# ── App setup ────────────────────────────────────────────────────────────────

app = Flask(__name__, static_folder="static")
app.config["SECRET_KEY"]              = "replace-with-env-variable"
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

CORS(app, origins="*")
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="gevent")

# ── RapidGuard blueprints ─────────────────────────────────────────────────────

app.register_blueprint(incidents_bp,  url_prefix="/api/v1/incidents")
app.register_blueprint(responders_bp, url_prefix="/api/v1/responders")
app.register_blueprint(users_bp,      url_prefix="/api/v1/users")
app.register_blueprint(reports_bp,    url_prefix="/api/v1/reports")

# ── In-memory stores (Live Location) ─────────────────────────────────────────

locations = {}   # { user_id: { user_id, name, lat, lng, updated_at } }
incidents = {}   # { incident_id: { ... } }  — LIVE incidents (not RapidGuard admin ones)

# ── Static pages ──────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Live Location Dashboard."""
    return send_from_directory("static", "dashboard.html")


@app.route("/admin")
def admin():
    """RapidGuard Admin Dashboard."""
    return send_from_directory("static", "admin-dashboard.html")


# ── Health check ──────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "active_users": len(locations),
        "live_incidents": len(incidents),
    })


# ── Live Location REST API ────────────────────────────────────────────────────

@app.route("/locations", methods=["GET"])
def get_locations():
    return jsonify(list(locations.values()))


@app.route("/locations/<user_id>", methods=["POST"])
def update_location(user_id):
    data = request.get_json()
    locations[user_id] = {
        "user_id":    user_id,
        "name":       data.get("name"),
        "lat":        data.get("lat"),
        "lng":        data.get("lng"),
        "updated_at": datetime.utcnow().isoformat(),
    }
    socketio.emit("locations_update", list(locations.values()))
    return jsonify(locations[user_id])


@app.route("/locations/<user_id>", methods=["DELETE"])
def remove_location(user_id):
    if user_id in locations:
        del locations[user_id]
    socketio.emit("locations_update", list(locations.values()))
    return jsonify({"deleted": True})


# ── Live Incidents REST API (no auth — field app) ─────────────────────────────

@app.route("/incidents", methods=["GET"])
def get_incidents():
    return jsonify(list(incidents.values()))


@app.route("/incidents", methods=["POST"])
def create_incident():
    data        = request.get_json()
    incident_id = str(uuid.uuid4())
    incident    = {
        "id":         incident_id,
        "type":       data.get("type", "INCIDENT"),
        "user_id":    data.get("user_id"),
        "name":       data.get("name"),
        "lat":        data.get("lat"),
        "lng":        data.get("lng"),
        "message":    data.get("message"),
        "status":     "active",
        "created_at": datetime.utcnow().isoformat(),
    }
    incidents[incident_id] = incident
    socketio.emit("new_incident", incident)
    return jsonify(incident), 201


@app.route("/incidents/<incident_id>", methods=["PATCH"])
def update_incident(incident_id):
    if incident_id not in incidents:
        return jsonify({"error": "Not found"}), 404
    data = request.get_json()
    incidents[incident_id].update(data)
    socketio.emit("incident_updated", incidents[incident_id])
    return jsonify(incidents[incident_id])


# ── SocketIO events ───────────────────────────────────────────────────────────

@socketio.on("connect")
def on_connect():
    emit("locations_update", list(locations.values()))
    emit("incidents_update", list(incidents.values()))


# ── Error handlers ────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return {"error": "Resource not found"}, 404


@app.errorhandler(403)
def forbidden(e):
    return {"error": "Forbidden — insufficient role"}, 403


@app.errorhandler(401)
def unauthorized(e):
    return {"error": "Unauthorised — invalid or missing token"}, 401


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("RapidGuard + Live Location running on http://localhost:5001")
    print("  Dashboard : http://localhost:5001/")
    print("  Admin     : http://localhost:5001/admin")
    print("  Press Ctrl+C to stop\n")
    try:
        socketio.run(app, host="0.0.0.0", port=5001, debug=True, use_reloader=False)
    except KeyboardInterrupt:
        print("\nServer stopped.")
