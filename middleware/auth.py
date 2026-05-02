"""
middleware/auth.py
------------------
JWT validation + Role-Based Access Control (RBAC).

Every protected route calls `require_role("admin")` (or other roles).
The middleware:
  1. Reads the Authorization header  →  Bearer <token>
  2. Decodes + verifies the JWT
  3. Checks the caller's role against what the route requires
  4. Attaches the decoded payload to Flask's `g` so routes can read it

TOKEN PAYLOAD SHAPE (what your auth service must put in the JWT):
{
  "sub":   "U003",           # user id
  "name":  "Nomsa Dube",
  "role":  "admin",          # citizen | responder | admin
  "zone":  "Zone A",         # optional — used by responder routes
  "iat":   1713600000,
  "exp":   1713686400
}

SWAP-IN POINT:
  Replace the SECRET_KEY constant with os.environ["SECRET_KEY"] and
  make sure your auth service signs tokens with the same secret + HS256.
"""

import functools
from flask import request, g, abort, current_app
import jwt


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_token() -> str:
    """Pull the raw JWT string out of the Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        abort(401)
    return auth_header.split(" ", 1)[1]


def _decode_token(token: str) -> dict:
    """Verify signature + expiry and return the payload dict."""
    try:
        payload = jwt.decode(
            token,
            current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
        )
        return payload
    except jwt.ExpiredSignatureError:
        abort(401)   # token expired
    except jwt.InvalidTokenError:
        abort(401)   # bad signature / malformed


# ---------------------------------------------------------------------------
# Role hierarchy
# ---------------------------------------------------------------------------

ROLE_HIERARCHY = {
    "citizen":   0,
    "responder": 1,
    "admin":     2,
}


def _has_role(user_role: str, required_role: str) -> bool:
    """
    Return True if the caller's role is >= the required role.
    e.g. admin can call responder-level routes.
    """
    return ROLE_HIERARCHY.get(user_role, -1) >= ROLE_HIERARCHY.get(required_role, 99)


# ---------------------------------------------------------------------------
# Decorator
# ---------------------------------------------------------------------------

def require_role(required_role: str):
    """
    Usage:
        @incidents_bp.route("/")
        @require_role("admin")
        def list_incidents():
            caller = g.current_user   # {"sub": "U003", "role": "admin", ...}
            ...
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            token   = _extract_token()
            payload = _decode_token(token)

            if not _has_role(payload.get("role", ""), required_role):
                abort(403)

            # Make caller info available inside the route
            g.current_user = payload
            return fn(*args, **kwargs)
        return wrapper
    return decorator
