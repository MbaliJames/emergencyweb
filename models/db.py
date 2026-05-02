"""
models/db.py
------------
Database access layer — ALL SQL / ORM calls live here.

Every function is a clear swap-in point: replace the mock data
with your real PostgreSQL queries (psycopg2, SQLAlchemy, etc.).

SWAP-IN PATTERN:
    # Before (mock):
    return INCIDENTS_STORE.get(incident_id)

    # After (psycopg2 example):
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT * FROM incidents WHERE id = %s", (incident_id,)
        ).fetchone()
        return dict(row) if row else None

TABLE REFERENCE (from your ERD):
    USERS, INCIDENTS, ALERTS, LOCATION_TRACKS,
    INCIDENT_LOGS, AI_RISK_SCORES, NOTIFICATIONS
"""

from datetime import datetime


# ---------------------------------------------------------------------------
# In-memory stores (replace with DB calls)
# ---------------------------------------------------------------------------

INCIDENTS_STORE = {
    "INC-001": {
        "id": "INC-001", "type": "Medical", "location": "Zone A - Berea",
        "status": "open", "priority": 5, "responder_id": None,
        "responder_name": None, "zone": "Zone A",
        "created_at": "2026-04-21T10:00:00Z",
        "logs": [
            {"time": "2026-04-21T10:00:00Z", "action": "Incident created", "author": "system"},
            {"time": "2026-04-21T10:00:05Z", "action": "AI risk score assigned: P5", "author": "ai-service"},
        ]
    },
    "INC-002": {
        "id": "INC-002", "type": "Fire", "location": "Zone B - Musgrave",
        "status": "assigned", "priority": 4, "responder_id": "R001",
        "responder_name": "R. Dlamini", "zone": "Zone B",
        "created_at": "2026-04-21T09:52:00Z",
        "logs": [
            {"time": "2026-04-21T09:52:00Z", "action": "Incident created", "author": "system"},
            {"time": "2026-04-21T09:53:00Z", "action": "Assigned to R. Dlamini", "author": "admin"},
        ]
    },
}

RESPONDERS_STORE = {
    "R001": {"id": "R001", "name": "R. Dlamini",  "zone": "Zone B", "status": "on-scene",  "lat": -29.86, "lng": 30.99, "active_incidents": 1},
    "R002": {"id": "R002", "name": "T. Mthembu",  "zone": "Zone C", "status": "en-route",  "lat": -29.87, "lng": 31.00, "active_incidents": 1},
    "R003": {"id": "R003", "name": "S. Nkosi",    "zone": "Zone A", "status": "available", "lat": -29.84, "lng": 31.02, "active_incidents": 0},
    "R004": {"id": "R004", "name": "P. Cele",     "zone": "Zone D", "status": "available", "lat": -29.83, "lng": 31.03, "active_incidents": 0},
    "R005": {"id": "R005", "name": "B. Zuma",     "zone": "Zone A", "status": "offline",   "lat": None,   "lng": None,  "active_incidents": 0},
}

USERS_STORE = {
    "U001": {"id": "U001", "name": "Ayanda Khumalo", "role": "citizen",   "phone": "+27821110001", "status": "active"},
    "U002": {"id": "U002", "name": "Sipho Ndlovu",   "role": "responder", "phone": "+27832220002", "status": "active"},
    "U003": {"id": "U003", "name": "Nomsa Dube",     "role": "admin",     "phone": "+27843330003", "status": "active"},
    "U004": {"id": "U004", "name": "Lwazi Mthethwa", "role": "citizen",   "phone": "+27714440004", "status": "suspended"},
}


# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------

def get_all_incidents(status=None, zone=None, priority=None):
    """
    SWAP: SELECT * FROM incidents WHERE ... ORDER BY priority DESC, created_at DESC
    """
    results = list(INCIDENTS_STORE.values())
    if status:
        results = [i for i in results if i["status"] == status]
    if zone:
        results = [i for i in results if i["zone"] == zone]
    if priority:
        results = [i for i in results if i["priority"] == int(priority)]
    return results


def get_incident_by_id(incident_id):
    """SWAP: SELECT * FROM incidents WHERE id = %s"""
    return INCIDENTS_STORE.get(incident_id)


def update_incident_priority(incident_id, new_priority, reason, admin_id):
    """
    SWAP:
        UPDATE incidents SET priority = %s WHERE id = %s;
        INSERT INTO incident_logs (incident_id, action, author, time) VALUES (...)
    """
    if incident_id not in INCIDENTS_STORE:
        return None
    INCIDENTS_STORE[incident_id]["priority"] = new_priority
    INCIDENTS_STORE[incident_id]["logs"].append({
        "time": datetime.utcnow().isoformat() + "Z",
        "action": f"Priority overridden to P{new_priority} — reason: {reason}",
        "author": admin_id,
    })
    return INCIDENTS_STORE[incident_id]


def assign_responder_to_incident(incident_id, responder_id, admin_id):
    """
    SWAP:
        UPDATE incidents SET responder_id = %s, status = 'assigned' WHERE id = %s;
        INSERT INTO incident_logs ...
    """
    incident  = INCIDENTS_STORE.get(incident_id)
    responder = RESPONDERS_STORE.get(responder_id)
    if not incident or not responder:
        return None, "incident or responder not found"
    if responder["status"] == "offline":
        return None, "responder is offline"

    incident["responder_id"]   = responder_id
    incident["responder_name"] = responder["name"]
    incident["status"]         = "assigned"
    incident["logs"].append({
        "time":   datetime.utcnow().isoformat() + "Z",
        "action": f"Reassigned to {responder['name']} by admin",
        "author": admin_id,
    })
    return incident, None


def update_incident_status(incident_id, new_status, admin_id):
    """SWAP: UPDATE incidents SET status = %s WHERE id = %s; + log insert"""
    if incident_id not in INCIDENTS_STORE:
        return None
    INCIDENTS_STORE[incident_id]["status"] = new_status
    INCIDENTS_STORE[incident_id]["logs"].append({
        "time":   datetime.utcnow().isoformat() + "Z",
        "action": f"Status changed to {new_status}",
        "author": admin_id,
    })
    return INCIDENTS_STORE[incident_id]


def create_incident(incident_type, location, zone, description, priority, created_by, ai_meta):
    """
    SWAP:
        INSERT INTO incidents (type, location, zone, description, priority, status, created_by, created_at)
        VALUES (%s, %s, %s, %s, %s, 'open', %s, now()) RETURNING id;
        INSERT INTO ai_risk_scores (incident_id, priority, confidence, reasoning, source)
        VALUES (%s, %s, %s, %s, %s);
    """
    import uuid
    incident_id = "INC-" + str(uuid.uuid4())[:6].upper()
    now = datetime.utcnow().isoformat() + "Z"
    incident = {
        "id":             incident_id,
        "type":           incident_type,
        "location":       location,
        "zone":           zone,
        "description":    description,
        "status":         "open",
        "priority":       priority,
        "responder_id":   None,
        "responder_name": None,
        "created_at":     now,
        "logs": [
            {"time": now, "action": "Incident created", "author": created_by},
            {
                "time":   now,
                "action": (
                    f"AI risk score assigned: P{ai_meta['priority']} "
                    f"(confidence {ai_meta['confidence']}%) — {ai_meta['reasoning']}"
                ),
                "author": "ai-service",
            },
        ],
    }
    INCIDENTS_STORE[incident_id] = incident
    return incident


# ---------------------------------------------------------------------------
# Responders
# ---------------------------------------------------------------------------

def get_all_responders(status=None):
    """SWAP: SELECT * FROM users JOIN location_tracks ... WHERE role = 'responder'"""
    results = list(RESPONDERS_STORE.values())
    if status:
        results = [r for r in results if r["status"] == status]
    return results


def get_responder_location(responder_id):
    """SWAP: SELECT lat, lng, updated_at FROM location_tracks WHERE user_id = %s ORDER BY updated_at DESC LIMIT 1"""
    r = RESPONDERS_STORE.get(responder_id)
    if not r:
        return None
    return {"responder_id": responder_id, "lat": r["lat"], "lng": r["lng"], "status": r["status"]}


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def get_all_users(role=None):
    """SWAP: SELECT * FROM users WHERE role = %s (optional)"""
    results = list(USERS_STORE.values())
    if role:
        results = [u for u in results if u["role"] == role]
    return results


def get_user_by_id(user_id):
    """SWAP: SELECT * FROM users WHERE id = %s"""
    return USERS_STORE.get(user_id)


def update_user_role(user_id, new_role):
    """SWAP: UPDATE users SET role = %s WHERE id = %s"""
    if user_id not in USERS_STORE:
        return None
    USERS_STORE[user_id]["role"] = new_role
    return USERS_STORE[user_id]


def update_user_status(user_id, new_status):
    """SWAP: UPDATE users SET status = %s WHERE id = %s"""
    if user_id not in USERS_STORE:
        return None
    USERS_STORE[user_id]["status"] = new_status
    return USERS_STORE[user_id]


def delete_user(user_id):
    """SWAP: DELETE FROM users WHERE id = %s"""
    if user_id not in USERS_STORE:
        return False
    del USERS_STORE[user_id]
    return True


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

def get_monthly_summary():
    """
    SWAP:
        SELECT
            COUNT(*) AS total,
            AVG(EXTRACT(EPOCH FROM (resolved_at - created_at))/60) AS avg_response_minutes,
            SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) AS resolved
        FROM incidents
        WHERE created_at >= date_trunc('month', now())
    """
    return {
        "total_incidents":       142,
        "avg_response_minutes":  4.2,
        "resolution_rate_pct":   94,
        "open_incidents":        2,
    }


def get_zone_hotspots():
    """
    SWAP:
        SELECT zone, COUNT(*) AS incident_count
        FROM incidents
        WHERE created_at >= date_trunc('month', now())
        GROUP BY zone
        ORDER BY incident_count DESC
    """
    return [
        {"zone": "Zone D", "incident_count": 52, "responder_count": 3},
        {"zone": "Zone A", "incident_count": 37, "responder_count": 2},
        {"zone": "Zone B", "incident_count": 29, "responder_count": 2},
        {"zone": "Zone C", "incident_count": 24, "responder_count": 1},
    ]
