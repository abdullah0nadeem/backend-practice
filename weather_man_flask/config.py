"""Config loader for weather_man_flask."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True)
class Config:
    api_key: str
    base_url: str = "https://api.openweathermap.org/data/2.5"
    units: str = "metric"
    timeout_seconds: float = 10.0
    cache_ttl_seconds: int = 300

    @classmethod
    def from_env(cls) -> Config:
        api_key = os.environ.get("OWM_API_KEY", "").strip()
        if not api_key:
            raise ConfigError(
                "Missing OWM_API_KEY environment variable. "
                "Get a key at https://openweathermap.org/api and export it."
            )
        ttl_raw = os.environ.get("WEATHER_CACHE_TTL", "300").strip()
        try:
            ttl = int(ttl_raw)
        except ValueError as exc:
            raise ConfigError(f"Invalid WEATHER_CACHE_TTL: {ttl_raw}") from exc
        if ttl < 0:
            raise ConfigError("WEATHER_CACHE_TTL must be >= 0.")
        return cls(api_key=api_key, cache_ttl_seconds=ttl)
