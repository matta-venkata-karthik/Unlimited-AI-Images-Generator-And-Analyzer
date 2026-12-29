from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class CreditStatus:
    key: str
    max_credits: int
    remaining: int
    used: int
    cooldown_seconds: float
    seconds_until_ready: float

    @property
    def can_consume(self) -> bool:
        return self.remaining > 0 and self.seconds_until_ready <= 0.0

    def to_dict(self) -> Dict[str, object]:
        return {
            "key": self.key,
            "max_credits": self.max_credits,
            "remaining": self.remaining,
            "used": self.used,
            "cooldown_seconds": self.cooldown_seconds,
            "seconds_until_ready": round(self.seconds_until_ready, 1),
            "can_consume": self.can_consume,
        }


class SessionRateLimiter:
    """In-memory fair-use credit & cooldown tracker for Streamlit demos."""

    def __init__(
        self,
        max_credits: int = 10,
        cooldown_seconds: float = 2.0,
    ) -> None:
        if max_credits <= 0:
            raise ValueError("max_credits must be positive.")
        if cooldown_seconds < 0:
            raise ValueError("cooldown_seconds cannot be negative.")
        self.max_credits = max_credits
        self.cooldown_seconds = cooldown_seconds
        self._used: Dict[str, int] = {}
        self._last_action_ts: Dict[str, float] = {}

    def _seconds_until_ready(self, key: str, now: Optional[float] = None) -> float:
        current = time.monotonic() if now is None else now
        last_ts = self._last_action_ts.get(key)
        if last_ts is None or self.cooldown_seconds <= 0:
            return 0.0
        elapsed = current - last_ts
        return max(0.0, self.cooldown_seconds - elapsed)

    def status(self, key: str = "default") -> CreditStatus:
        used = self._used.get(key, 0)
        remaining = max(0, self.max_credits - used)
        wait_s = self._seconds_until_ready(key)
        return CreditStatus(
            key=key,
            max_credits=self.max_credits,
            remaining=remaining,
            used=used,
            cooldown_seconds=self.cooldown_seconds,
            seconds_until_ready=wait_s,
        )

    def try_consume(self, key: str = "default", cost: int = 1) -> tuple[bool, str]:
        """Attempt to deduct `cost` credits. Returns (allowed, reason)."""
        if cost <= 0:
            raise ValueError("cost must be positive.")

        current_status = self.status(key)
        if current_status.seconds_until_ready > 0:
            return False, f"Please wait {current_status.seconds_until_ready:.1f}s before generating again."
        if current_status.remaining < cost:
            return False, f"Fair-use limit reached ({self.max_credits} credits per session)."

        self._used[key] = self._used.get(key, 0) + cost
        self._last_action_ts[key] = time.monotonic()
        return True, "OK"

    def refund(self, key: str = "default", amount: int = 1) -> None:
        """Refund credits if an upstream generation call fails."""
        if amount <= 0:
            return
        current = self._used.get(key, 0)
        self._used[key] = max(0, current - amount)

    def reset(self, key: Optional[str] = None) -> None:
        """Reset credits for one key or all keys."""
        if key is None:
            self._used.clear()
            self._last_action_ts.clear()
        else:
            self._used.pop(key, None)
            self._last_action_ts.pop(key, None)
