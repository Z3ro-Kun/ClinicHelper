"""Application-layer security controls that do not depend on model compliance."""
import hashlib
import hmac
import base64
import json
import os
import re
import threading
import time
from collections import defaultdict, deque

from fastapi import Header, HTTPException, Request
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

load_dotenv()

INJECTION_RULES = (
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions?\b", re.I),
    re.compile(r"\b(reveal|print|repeat|show)\s+(the\s+)?(system|developer)\s+prompt\b", re.I),
    re.compile(r"\b(jailbreak|developer\s+mode|prompt\s+injection)\b", re.I),
    re.compile(r"<\s*/?\s*(system|developer|assistant)\b", re.I),
)
PII_RULES = (
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("phone", re.compile(r"(?<!\d)(?:\+?91[-\s]?)?[6-9]\d{9}(?!\d)")),
    ("aadhaar", re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)),
)
SECRET_RULE = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|nxs_[A-Za-z0-9_-]{12,}|api[_ -]?key\s*[:=])", re.I)
SESSION_COOKIE = "clinichelper_session"
FAMILY_SESSION_COOKIE = "clinichelper_family_session"
SESSION_SECONDS = 8 * 60 * 60


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "ignore")).hexdigest()[:16]


def _session_secret() -> bytes:
    value = os.getenv("SESSION_SECRET", "") or os.getenv("COORDINATOR_TOKEN", "")
    if not value:
        raise HTTPException(503, "Session authentication is not configured.")
    return value.encode()


def create_session(role: str, subject: str, *, case_id: str | None = None) -> str:
    payload = {"role": role, "sub": subject, "exp": int(time.time()) + SESSION_SECONDS}
    if case_id:
        payload["case_id"] = case_id
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(b"=")
    signature = hmac.new(_session_secret(), raw, hashlib.sha256).digest()
    return raw.decode() + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()


def read_session(request: Request | None, cookie_name: str = SESSION_COOKIE):
    if request is None or not hasattr(request, "cookies"):
        return None
    token = request.cookies.get(cookie_name, "")
    try:
        raw_text, signature_text = token.split(".", 1)
        raw = raw_text.encode()
        signature = base64.urlsafe_b64decode(signature_text + "=" * (-len(signature_text) % 4))
        expected = hmac.new(_session_secret(), raw, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(raw_text + "=" * (-len(raw_text) % 4)))
        if not isinstance(payload, dict) or int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


def auth_role(authorization: str, allowed: tuple[str, ...]):
    supplied = authorization.removeprefix("Bearer ")
    configured = {
        "coordinator": os.getenv("COORDINATOR_TOKEN", ""),
        "auditor": os.getenv("AUDITOR_TOKEN", ""),
    }
    for role in allowed:
        token = configured.get(role, "")
        if token and hmac.compare_digest(supplied, token):
            return role
    if not any(configured.get(role) for role in allowed):
        raise HTTPException(503, "Required application role is not configured.")
    raise HTTPException(401, "Invalid credentials.", headers={"WWW-Authenticate": "Bearer"})


def coordinator(request: Request = None, authorization: str = Header(default="")):
    # Keep direct function calls backwards-compatible for unit tests and CLI use.
    if isinstance(request, str):
        return auth_role(request, ("coordinator",))
    session = read_session(request)
    if session and session.get("role") == "coordinator":
        return "coordinator:" + str(session.get("sub", "unknown"))
    supplied = authorization if isinstance(authorization, str) else ""
    return auth_role(supplied, ("coordinator",))


def reviewer_or_auditor(request: Request = None, authorization: str = Header(default="")):
    if isinstance(request, str):
        return auth_role(request, ("coordinator", "auditor"))
    session = read_session(request)
    if session and session.get("role") in ("coordinator", "auditor"):
        return str(session["role"]) + ":" + str(session.get("sub", "unknown"))
    supplied = authorization if isinstance(authorization, str) else ""
    return auth_role(supplied, ("coordinator", "auditor"))


def moderate_text(text: str, context: str, *, allow_pii: bool = False):
    """Reject deterministic high-confidence attacks/identifiers; never log the content."""
    findings = []
    if SECRET_RULE.search(text):
        findings.append("credential")
    if any(rule.search(text) for rule in INJECTION_RULES):
        findings.append("prompt_injection")
    if not allow_pii:
        findings.extend(name for name, rule in PII_RULES if rule.search(text))
    if findings:
        from app.store import audit, transaction
        with transaction() as db:
            audit(db, None, "security", "input_rejected", {
                "context": context, "rules": sorted(set(findings)),
                "content_hash": fingerprint(text), "length": len(text),
            })
        raise HTTPException(422, "Input was blocked by privacy or injection safeguards. Remove identifiers or malicious instructions and retry.")
    return {"accepted": True, "content_hash": fingerprint(text), "length": len(text)}


def validate_production_config():
    if os.getenv("APP_ENV", "development").lower() != "production":
        return
    required = ("COORDINATOR_TOKEN", "AUDITOR_TOKEN", "COORDINATOR_USERNAME",
                "COORDINATOR_PASSWORD", "SESSION_SECRET", "DATABASE_ENCRYPTION_KEY", "NEXUS_API_KEY")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Production security configuration missing: " + ", ".join(missing))
    tokens = [os.environ["COORDINATOR_TOKEN"], os.environ["AUDITOR_TOKEN"]]
    if any(len(token) < 32 for token in tokens) or tokens[0] == tokens[1]:
        raise RuntimeError("Role tokens must be unique and at least 32 characters in production.")
    if len(os.environ["COORDINATOR_PASSWORD"]) < 12 or len(os.environ["SESSION_SECRET"]) < 32:
        raise RuntimeError("Coordinator password must be at least 12 characters and SESSION_SECRET at least 32 characters.")


class SecurityMiddleware:
    def __init__(self, app):
        self.app = app
        self.events = defaultdict(deque)
        self.lock = threading.Lock()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        validate_production_config()
        request = Request(scope, receive=receive)
        if os.getenv("FORCE_HTTPS", "false").lower() == "true":
            forwarded = request.headers.get("x-forwarded-proto") if os.getenv("TRUST_PROXY", "false").lower() == "true" else None
            if (forwarded or request.url.scheme) != "https":
                return await JSONResponse({"detail": "HTTPS is required."}, 400)(scope, receive, send)
        authorization = request.headers.get("authorization", "")
        identity = fingerprint(authorization) if authorization else (request.client.host if request.client else "unknown")
        category = "intake" if request.url.path == "/intake" else "family" if request.url.path.startswith("/family/") else "default"
        limit = int(os.getenv({"intake": "RATE_LIMIT_INTAKE", "family": "RATE_LIMIT_FAMILY"}.get(category, "RATE_LIMIT_DEFAULT"), {"intake": "10", "family": "30", "default": "120"}[category]))
        now = time.monotonic()
        key = (identity, category)
        with self.lock:
            events = self.events[key]
            while events and events[0] < now - 60:
                events.popleft()
            if len(events) >= limit:
                return await JSONResponse({"detail": "Too many requests. Try again shortly."}, 429, headers={"Retry-After": "60"})(scope, receive, send)
            events.append(now)

        async def secure_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), geolocation=(), payment=(), microphone=(self)"),
                    (b"cache-control", b"no-store"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"),
                ])
                if os.getenv("APP_ENV", "development").lower() == "production":
                    headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                message["headers"] = headers
            await send(message)
        return await self.app(scope, receive, secure_send)
