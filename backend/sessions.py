"""Thread-safe per-visitor synthetic sandbox isolation with bounded LRU/TTL eviction."""

from __future__ import annotations

import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from backend.approvals import ApprovalStore
from backend.config import Settings
from backend.data.store import LocalDemoStore
from backend.llm.groq_client import TalentOpsAgent
from backend.telemetry import TelemetryTracker

SESSION_COOKIE_NAME = "talentops_sid"


@dataclass
class VisitorSession:
    """Isolated synthetic HR/recruiting sandbox owned by one visitor session."""

    session_id: str
    store: LocalDemoStore
    approvals: ApprovalStore
    telemetry: TelemetryTracker
    agent: TalentOpsAgent
    last_accessed: float = field(default_factory=time.monotonic)


class SessionSandboxManager:
    """Manages bounded in-memory per-visitor demo sandboxes without exposing server secrets."""

    def __init__(
        self,
        settings: Settings,
        global_telemetry: TelemetryTracker,
        groq_client: Any = None,
    ) -> None:
        self._settings = settings
        self._global_telemetry = global_telemetry
        self._groq_client = groq_client
        self._sessions: OrderedDict[str, VisitorSession] = OrderedDict()
        self._lock = Lock()

    def _evict_stale_locked(self, now: float) -> None:
        ttl = self._settings.demo_session_ttl_seconds
        expired = [sid for sid, sess in self._sessions.items() if now - sess.last_accessed > ttl]
        for sid in expired:
            self._sessions.pop(sid, None)
        while len(self._sessions) >= self._settings.max_demo_sessions:
            self._sessions.popitem(last=False)

    def get_or_create(self, incoming_sid: str | None) -> tuple[VisitorSession, bool]:
        """Return (session, is_new_cookie). Creates a fresh isolated sandbox if absent/expired."""
        now = time.monotonic()
        with self._lock:
            self._evict_stale_locked(now)
            if incoming_sid and incoming_sid in self._sessions:
                sess = self._sessions[incoming_sid]
                sess.last_accessed = now
                self._sessions.move_to_end(incoming_sid)
                return sess, False

            sid = secrets.token_urlsafe(24)
            store = LocalDemoStore()
            approvals = ApprovalStore()
            telemetry = TelemetryTracker(daily_token_budget=self._settings.session_token_budget)
            agent = TalentOpsAgent(
                settings=self._settings,
                store=store,
                approvals=approvals,
                telemetry=telemetry,
                global_telemetry=self._global_telemetry,
                groq_client=self._groq_client,
            )
            sess = VisitorSession(
                session_id=sid,
                store=store,
                approvals=approvals,
                telemetry=telemetry,
                agent=agent,
                last_accessed=now,
            )
            self._sessions[sid] = sess
            return sess, True

    def active_count(self) -> int:
        with self._lock:
            self._evict_stale_locked(time.monotonic())
            return len(self._sessions)
