# ERCA Admin Backend — Flask

Emergency Response Coordination App · Admin microservice

---

## Project Structure

```
erca-backend/
├── app.py                  # App factory + blueprint registration
├── requirements.txt
├── middleware/
│   └── auth.py             # JWT validation + RBAC decorator
├── models/
│   └── db.py               # All DB calls (swap mock data → real queries here)
└── routes/
    ├── incidents.py        # Incident management endpoints
    ├── responders.py       # Responder monitoring endpoints
    ├── users.py            # User management endpoints
    └── reports.py          # Analytics + export endpoints
```

---

## Setup

```bash
pip install -r requirements.txt
python app.py
```

Server runs at `http://localhost:5000`

---

## Authentication

Every endpoint requires a JWT in the Authorization header:

```
Authorization: Bearer <token>
```

The token must have role: `"admin"`. Your auth service signs tokens with
the same `SECRET_KEY` set in `app.py` using HS256.

---

## Endpoints

### Incidents
| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/incidents/` | List all — filter by `?status=`, `?zone=`, `?priority=` |
| GET | `/api/v1/incidents/<id>` | Single incident + audit log |
| PATCH | `/api/v1/incidents/<id>/priority` | Override AI risk score |
| PATCH | `/api/v1/incidents/<id>/assign` | Reassign responder |
| PATCH | `/api/v1/incidents/<id>/status` | Change lifecycle status |

### Responders
| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/responders/` | All responders + live status — filter by `?status=` |
| GET | `/api/v1/responders/<id>/location` | Last known GPS |

### Users
| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/users/` | All users — filter by `?role=` |
| GET | `/api/v1/users/<id>` | Single user |
| PATCH | `/api/v1/users/<id>/role` | Change role |
| PATCH | `/api/v1/users/<id>/status` | Suspend / reactivate |
| DELETE | `/api/v1/users/<id>` | Delete account |

### Reports
| Method | URL | Description |
|--------|-----|-------------|
| GET | `/api/v1/reports/summary` | Monthly KPI summary |
| GET | `/api/v1/reports/hotspots` | Zone incident counts |
| GET | `/api/v1/reports/export` | Download `?format=csv\|pdf&month=YYYY-MM` |

---

## Connecting Your Database

All DB logic lives in `models/db.py`. Each function has a `# SWAP:` comment
with the exact SQL to replace the mock data with. Example:

```python
# Before (mock):
def get_all_incidents(...):
    return list(INCIDENTS_STORE.values())

# After (psycopg2):
def get_all_incidents(status=None, zone=None, priority=None):
    with get_db_connection() as conn:
        query = "SELECT * FROM incidents WHERE 1=1"
        params = []
        if status:
            query += " AND status = %s"; params.append(status)
        ...
        return conn.execute(query, params).fetchall()
```
