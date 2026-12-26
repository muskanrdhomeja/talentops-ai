"""Lightweight in-memory telemetry for token usage, latency, tool calls, and budget tracking."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from threading import Lock
from typing import Any


class TelemetryTracker:
    """Tracks cumulative usage metrics without storing raw prompts or secrets."""

    def __init__(self, daily_token_budget: int = 250_000) -> None:
        self._lock = Lock()
        self.daily_token_budget = daily_token_budget
        self._day = datetime.now(UTC).strftime("%Y-%m-%d")
        self._requests = 0
        self._errors = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._latencies_ms: list[float] = []
        self._tool_counts: Counter[str] = Counter()
        self._mode_counts: Counter[str] = Counter()
        self._security_blocks = 0

    def _roll_day_if_needed(self) -> None:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._day:
            self._day = today
            self._prompt_tokens = 0
            self._completion_tokens = 0

    def record_request(
        self,
        mode: str,
        latency_ms: float,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        tool_names: list[str] | None = None,
        error: bool = False,
        security_blocked: bool = False,
    ) -> None:
        with self._lock:
            self._roll_day_if_needed()
            self._requests += 1
            if error:
                self._errors += 1
            if security_blocked:
                self._security_blocks += 1
            self._prompt_tokens += max(0, prompt_tokens)
            self._completion_tokens += max(0, completion_tokens)
            self._latencies_ms.append(max(0.0, latency_ms))
            if len(self._latencies_ms) > 500:
                self._latencies_ms = self._latencies_ms[-500:]
            self._mode_counts[mode] += 1
            for tool in tool_names or []:
                self._tool_counts[tool] += 1

    def budget_remaining(self) -> int:
        with self._lock:
            self._roll_day_if_needed()
            used = self._prompt_tokens + self._completion_tokens
            return max(0, self.daily_token_budget - used)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._roll_day_if_needed()
            total_tokens = self._prompt_tokens + self._completion_tokens
            avg_latency = (
                round(sum(self._latencies_ms) / len(self._latencies_ms), 1)
                if self._latencies_ms
                else 0.0
            )
            p95_latency = 0.0
            if self._latencies_ms:
                sorted_lat = sorted(self._latencies_ms)
                idx = min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))
                p95_latency = round(sorted_lat[idx], 1)
            return {
                "date": self._day,
                "total_requests": self._requests,
                "error_count": self._errors,
                "security_blocks": self._security_blocks,
                "prompt_tokens": self._prompt_tokens,
                "completion_tokens": self._completion_tokens,
                "total_tokens": total_tokens,
                "daily_token_budget": self.daily_token_budget,
                "budget_remaining": max(0, self.daily_token_budget - total_tokens),
                "budget_used_pct": round((total_tokens / self.daily_token_budget) * 100.0, 2)
                if self.daily_token_budget
                else 0.0,
                "avg_latency_ms": avg_latency,
                "p95_latency_ms": p95_latency,
                "modes": dict(self._mode_counts),
                "tool_calls": dict(self._tool_counts.most_common()),
            }

    def reset(self) -> None:
        with self._lock:
            self._requests = 0
            self._errors = 0
            self._prompt_tokens = 0
            self._completion_tokens = 0
            self._latencies_ms.clear()
            self._tool_counts.clear()
            self._mode_counts.clear()
            self._security_blocks = 0
