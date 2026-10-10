import threading
import time

from app.errors import APIError


class LoginRateLimiter:
    """Fixed-window counter kept in this process. It resets when the process stops."""

    def __init__(self) -> None:
        self._events: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._events.clear()

    def check(
        self,
        *,
        ip: str,
        email: str,
        window_seconds: int,
        per_ip: int,
        per_email: int,
    ) -> None:
        now = time.monotonic()
        with self._lock:
            self._hit(f"ip:{ip}", now, window_seconds, per_ip)
            self._hit(f"email:{email}", now, window_seconds, per_email)

    def _hit(self, key: str, now: float, window_seconds: int, limit: int) -> None:
        recent = [stamp for stamp in self._events.get(key, []) if now - stamp < window_seconds]
        if len(recent) >= limit:
            self._events[key] = recent
            raise APIError(
                429,
                "rate_limited",
                "Too many login attempts. Try again later.",
            )
        recent.append(now)
        self._events[key] = recent


login_rate_limiter = LoginRateLimiter()
