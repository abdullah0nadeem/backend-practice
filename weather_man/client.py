"""OpenWeatherMap API client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from config import Config


class WeatherAPIError(Exception):
    """Raised for any failure talking to OpenWeatherMap."""


@dataclass(frozen=True)
class CurrentWeather:
    city: str
    country: str
    description: str
    temp_c: float
    feels_like_c: float
    humidity: int
    wind_mps: float
    raw: dict[str, Any]


@dataclass(frozen=True)
class ForecastEntry:
    timestamp_utc: str
    temp_c: float
    description: str
    humidity: int
    wind_mps: float


@dataclass(frozen=True)
class Forecast:
    city: str
    country: str
    entries: tuple[ForecastEntry, ...]
    raw: dict[str, Any]


class OWMClient:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._session = requests.Session()

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> OWMClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        query = {**params, "appid": self._config.api_key, "units": self._config.units}

        url = f"{self._config.base_url}/{path}"
        try:
            response = self._session.get(
                url, params=query, timeout=self._config.timeout_seconds
            )
        except requests.RequestException as exc:
            raise WeatherAPIError(
                f"Network error calling OpenWeatherMap: {exc}"
            ) from exc

        if response.status_code == 401:
            raise WeatherAPIError("Invalid API key (401). Check OWM_API_KEY.")
        if response.status_code == 404:
            raise WeatherAPIError(
                "City not found (404). Check spelling or try 'City,CC'."
            )
        if response.status_code == 429:
            raise WeatherAPIError("Rate limit exceeded (429). Wait and retry.")
        if response.status_code >= 400:
            raise WeatherAPIError(
                f"OpenWeatherMap error {response.status_code}: {response.text[:200]}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise WeatherAPIError("Invalid JSON from OpenWeatherMap.") from exc

    def current(self, city: str) -> CurrentWeather:
        data = self._get("weather", {"q": city})
        weather = (data.get("weather") or [{}])[0]
        main = data.get("main") or {}
        wind = data.get("wind") or {}
        sys = data.get("sys") or {}
        return CurrentWeather(
            city=data.get("name", city),
            country=sys.get("country", ""),
            description=weather.get("description", ""),
            temp_c=float(main.get("temp", 0.0)),
            feels_like_c=float(main.get("feels_like", 0.0)),
            humidity=int(main.get("humidity", 0)),
            wind_mps=float(wind.get("speed", 0.0)),
            raw=data,
        )

    def forecast(self, city: str, kind: str) -> Forecast:
        """Fetch forecast for `city`.

        Both `"hourly"` and `"daily"` call the same OpenWeatherMap
        `/forecast` endpoint (free-tier 5-day / 3-hour forecast).
        `kind` only controls client-side post-processing: `"hourly"` returns
        the raw 3-hour slots; `"daily"` aggregates them to one entry per day.
        """
        if kind not in {"hourly", "daily"}:
            raise ValueError(f"Unknown forecast kind: {kind}")
        data = self._get("forecast", {"q": city})
        city_info = data.get("city") or {}
        raw_list = data.get("list") or []
        entries = [
            ForecastEntry(
                timestamp_utc=item.get("dt_txt", ""),
                temp_c=float((item.get("main") or {}).get("temp", 0.0)),
                description=((item.get("weather") or [{}])[0]).get("description", ""),
                humidity=int((item.get("main") or {}).get("humidity", 0)),
                wind_mps=float((item.get("wind") or {}).get("speed", 0.0)),
            )
            for item in raw_list
        ]

        if kind == "daily":
            entries = _aggregate_daily(entries)

        return Forecast(
            city=city_info.get("name", city),
            country=(city_info.get("country") or ""),
            entries=tuple(entries),
            raw=data,
        )


def _aggregate_daily(entries: list[ForecastEntry]) -> list[ForecastEntry]:
    """Reduce 3-hour entries to one per day using the
    12:00 slot when available."""

    by_date: dict[str, list[ForecastEntry]] = {}
    for entry in entries:
        date = entry.timestamp_utc.split(" ")[0] if entry.timestamp_utc else ""
        if not date:
            continue
        by_date.setdefault(date, []).append(entry)

    daily: list[ForecastEntry] = []
    for date, day_entries in by_date.items():
        noon = next(
            (e for e in day_entries if e.timestamp_utc.endswith("12:00:00")), None
        )
        picked = noon or day_entries[len(day_entries) // 2]
        daily.append(
            ForecastEntry(
                timestamp_utc=date,
                temp_c=picked.temp_c,
                description=picked.description,
                humidity=picked.humidity,
                wind_mps=picked.wind_mps,
            )
        )
    return daily
