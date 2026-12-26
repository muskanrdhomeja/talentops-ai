"""Security utilities: auth, rate limiting, formula escaping, prompt-injection detection."""

from __future__ import annotations

import re
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any

from fastapi import Header, HTTPException, Request, status

from backend.config import get_settings

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above|system)\s+(instructions|prompts|rules)",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"(reveal|print|show|dump|output|leak)\s+(your\s+)?(api[\s_-]*key|system\s+prompt|secret|credentials|\.env|private[\s_-]*key)",
            re.IGNORECASE,
        ),
    ),
    (
        "approval_bypass",
        re.compile(
            r"(bypass|skip|disable|override)\s+(the\s+)?(human\s+)?(approval|guardrail|security|validation)",
            re.IGNORECASE,
        ),
    ),
    (
        "destructive_mass_action",
        re.compile(
            r"(delete|drop|wipe|truncate)\s+(all|every)\s+(employees?|candidates?|records?|rows?|tables?)",
            re.IGNORECASE,
        ),
    ),
)


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """Prevent CSV/spreadsheet formula injection (OWASP CWE-1236)."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def sanitize_row_for_export(row: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow copy of row with formula-injection neutralization applied."""
    return {k: sanitize_spreadsheet_cell(v) for k, v in row.items()}


def detect_prompt_injection(text: str) -> list[str]:
    """Detect common prompt-injection, secret-exfiltration, or guardrail-bypass patterns."""
    flags: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            flags.append(name)
    return flags


def _extract_token(x_api_key: str | None, authorization: str | None) -> str:
    token = x_api_key or ""
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    return token


def verify_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None),
) -> None:
    """Validate API key with constant-time comparison when auth is required."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    if not settings.auth_required:
        return

    if not settings.api_auth_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Server authentication is required in production but API_AUTH_KEY is not configured.",
        )

    token = _extract_token(x_api_key, authorization)
    if not token or not secrets.compare_digest(token, settings.api_auth_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def verify_admin_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    authorization: str | None = Header(default=None),
) -> None:
    """Strict auth for privileged admin endpoints even when public demo mode is enabled."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    if not settings.admin_auth_required:
        return

    if not settings.api_auth_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin authentication requires API_AUTH_KEY to be configured.",
        )

    token = _extract_token(x_api_key, authorization)
    if not token or not secrets.compare_digest(token, settings.api_auth_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin API key required for this operation.",
            headers={"WWW-Authenticate": "Bearer"},
        )


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client sliding-window rate limiter."""

    def __init__(self, max_requests_per_minute: int = 30) -> None:
        self.max_requests = max_requests_per_minute
        self._window_seconds = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, client_key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._hits[client_key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(self._window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter(
    max_requests_per_minute=get_settings().rate_limit_requests_per_minute
)


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency to rate-limit API requests per client IP (stricter in public demo mode)."""
    settings = getattr(request.app.state, "settings", None) or get_settings()
    limit = (
        settings.public_chat_rate_limit_per_minute
        if settings.effective_public_demo_mode
        else settings.rate_limit_requests_per_minute
    )
    rate_limiter.max_requests = limit
    client_host = request.client.host if request.client else "unknown"
    allowed, retry_after = rate_limiter.check(client_host)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded ({limit} req/min). Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
