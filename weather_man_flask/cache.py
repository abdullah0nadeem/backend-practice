"""In-memory TTL cache for weather records."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class _Entry(Generic[T]):
    value: T
    expires_at: float


class TTLCache(Generic[T]):
    """Single-process in-memory cache with per-entry TTL.

    Not thread-safe; intended for Flask dev server (single worker).
    """

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._store: dict[str, _Entry[T]] = {}

    def get(self, key: str) -> T | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.monotonic() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: T) -> None:
        if self._ttl <= 0:
            return
        self._store[key] = _Entry(
            value=value, expires_at=time.monotonic() + self._ttl
        )

    def clear(self) -> None:
        self._store.clear()

    def stats(self) -> dict[str, Any]:
        now = time.monotonic()
        live = sum(
            1 for entry in self._store.values() if entry.expires_at > now
        )
        return {
            "ttl_seconds": self._ttl,
            "total_entries": len(self._store),
            "live_entries": live,
        }
