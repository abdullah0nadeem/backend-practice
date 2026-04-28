"""Config loader for weather_man."""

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

    @classmethod
    def from_env(cls) -> Config:
        api_key = os.environ.get("OWM_API_KEY", "").strip()
        if not api_key:
            raise ConfigError(
                "Missing OWM_API_KEY environment variable. "
                "Get a key at https://openweathermap.org/api and export it."
            )
        return cls(api_key=api_key)
