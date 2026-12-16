"""
auth.py — Authentication helpers for AssignEval
Handles: password hashing, JWT tokens, route protection
"""
import base64, hashlib, hmac, json, os, secrets, time
try:
    import bcrypt
except ImportError:  # Allows local/dev installs on Python versions without a bcrypt wheel.
    bcrypt = None
try:
    import jwt
except ImportError:  # PyJWT remains the preferred production dependency.
    jwt = None
_HAS_PYJWT = jwt is not None
from datetime import datetime, timedelta
from functools import wraps
from flask import request, jsonify

# ── Secret key ───────────────────────────────────────────────────────────────
_DEFAULT_SECRET = "assigneval-secret-change-in-production-2026"
SECRET_KEY = os.environ.get("JWT_SECRET", _DEFAULT_SECRET)
TOKEN_EXPIRY_DAYS = 7

if SECRET_KEY == _DEFAULT_SECRET:
    import warnings
    warnings.warn(
        "JWT_SECRET is not set — using insecure default. "
        "Set JWT_SECRET env var before deploying to production.",
        stacklevel=2
    )


# ── Password helpers ──────────────────────────────────────────────────────────
def hash_password(plain: str) -> str:
    if bcrypt:
        return bcrypt.hashpw(plain.encode(), bcrypt.gensalt(rounds=10)).decode()
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", plain.encode(), salt, 260000)
    return "pbkdf2_sha256$260000$%s$%s" % (base64.urlsafe_b64encode(salt).decode(), base64.urlsafe_b64encode(digest).decode())

def check_password(plain: str, hashed: str) -> bool:
    try:
        if hashed.startswith("pbkdf2_sha256$"):
            _, rounds, salt, expected = hashed.split("$", 3)
            actual = hashlib.pbkdf2_hmac("sha256", plain.encode(), base64.urlsafe_b64decode(salt), int(rounds))
            return hmac.compare_digest(base64.urlsafe_b64encode(actual).decode(), expected)
        return bool(bcrypt and bcrypt.checkpw(plain.encode(), hashed.encode()))
    except Exception:
        return False


# ── JWT helpers ───────────────────────────────────────────────────────────────
def create_token(user_id: int, username: str, role: str, institution: str = "") -> str:
    payload = {
        "user_id":    user_id,
        "username":   username,
        "role":       role,
        "institution": institution,
        "exp":        int((datetime.utcnow() + timedelta(days=TOKEN_EXPIRY_DAYS)).timestamp())
    }
    if _HAS_PYJWT:
        return jwt.encode(payload, SECRET_KEY, algorithm="HS256")
    body = base64.urlsafe_b64encode(json.dumps(payload, default=str, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
    return body + "." + signature

def decode_token(token: str) -> dict:
    if _HAS_PYJWT:
        return jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    try:
        body, signature = token.rsplit(".", 1)
        expected = hmac.new(SECRET_KEY.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if payload.get("exp", 0) < time.time():
            raise TimeoutError("expired")
        return payload
    except TimeoutError:
        raise ExpiredSignatureError()
    except Exception as exc:
        raise InvalidTokenError() from exc

class ExpiredSignatureError(Exception):
    pass

class InvalidTokenError(Exception):
    pass

if jwt is None:
    class _JwtCompat:
        ExpiredSignatureError = ExpiredSignatureError
        InvalidTokenError = InvalidTokenError
    jwt = _JwtCompat()


# ── Route decorators ──────────────────────────────────────────────────────────
def require_auth(f):
    """Protect any route — requires valid JWT token."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _extract_token()
        if not token:
            return jsonify({"error": "Login required", "code": "NO_TOKEN"}), 401
        try:
            payload = decode_token(token)
            request.user_id       = payload["user_id"]
            request.user_role     = payload["role"]
            request.username      = payload["username"]
            request.institution   = payload.get("institution", "")
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Session expired. Please log in again.", "code": "EXPIRED"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid session. Please log in again.", "code": "INVALID"}), 401
        return f(*args, **kwargs)
    return decorated

def require_teacher(f):
    """Only teachers and admins can access."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _extract_token()
        if not token:
            return jsonify({"error": "Login required", "code": "NO_TOKEN"}), 401
        try:
            payload = decode_token(token)
            if payload["role"] not in ("teacher", "admin"):
                return jsonify({"error": "Teacher access required", "code": "FORBIDDEN"}), 403
            request.user_id     = payload["user_id"]
            request.user_role   = payload["role"]
            request.username    = payload["username"]
            request.institution = payload.get("institution", "")
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Session expired. Please log in again.", "code": "EXPIRED"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid session.", "code": "INVALID"}), 401
        return f(*args, **kwargs)
    return decorated

def require_admin(f):
    """Only admins can access."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _extract_token()
        if not token:
            return jsonify({"error": "Login required"}), 401
        try:
            payload = decode_token(token)
            if payload["role"] != "admin":
                return jsonify({"error": "Admin access required"}), 403
            request.user_id   = payload["user_id"]
            request.user_role = payload["role"]
            request.username  = payload["username"]
        except Exception:
            return jsonify({"error": "Invalid session"}), 401
        return f(*args, **kwargs)
    return decorated

def _extract_token() -> str:
    """Pull token from Authorization header OR cookie."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return request.cookies.get("ae_token", "")
