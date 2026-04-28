"""OpenWeatherMap API client."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import requests

from config import Config


class WeatherAPIError(Exception):
    """Raised for any failure talking to OpenWeatherMap."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class CurrentWeather:
    city: str
    country: str
    description: str
    temp_c: float
    feels_like_c: float
    humidity: int
    wind_mps: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ForecastEntry:
    timestamp_utc: str
    temp_c: float
    description: str
    humidity: int
    wind_mps: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Forecast:
    city: str
    country: str
    entries: tuple[ForecastEntry, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "city": self.city,
            "country": self.country,
            "entries": [entry.to_dict() for entry in self.entries],
        }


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
        query = {
            **params,
            "appid": self._config.api_key,
            "units": self._config.units,
        }

        url = f"{self._config.base_url}/{path}"
        try:
            response = self._session.get(
                url, params=query, timeout=self._config.timeout_seconds
            )
        except requests.RequestException as exc:
            raise WeatherAPIError(
                f"Network error calling OpenWeatherMap: {exc}", 502
            ) from exc

        if response.status_code == 401:
            raise WeatherAPIError(
                "Invalid API key (401). Check OWM_API_KEY.", 500
            )
        if response.status_code == 404:
            raise WeatherAPIError(
                "City not found. Check spelling or try 'City,CC'.", 404
            )
        if response.status_code == 429:
            raise WeatherAPIError("Rate limit exceeded. Wait and retry.", 429)
        if response.status_code >= 400:
            snippet = response.text[:200]
            raise WeatherAPIError(
                f"OpenWeatherMap error {response.status_code}: {snippet}",
                502,
            )

        try:
            return response.json()
        except ValueError as exc:
            raise WeatherAPIError(
                "Invalid JSON from OpenWeatherMap.", 502
            ) from exc

    def current(self, city: str) -> CurrentWeather:
        data = self._get("weather", {"q": city})
        weather = (data.get("weather") or [{}])[0]
        main = data.get("main") or {}
        wind = data.get("wind") or {}
        sys_block = data.get("sys") or {}
        return CurrentWeather(
            city=data.get("name", city),
            country=sys_block.get("country", ""),
            description=weather.get("description", ""),
            temp_c=float(main.get("temp", 0.0)),
            feels_like_c=float(main.get("feels_like", 0.0)),
            humidity=int(main.get("humidity", 0)),
            wind_mps=float(wind.get("speed", 0.0)),
        )

    def forecast(self, city: str, kind: str) -> Forecast:
        if kind not in {"hourly", "daily"}:
            raise WeatherAPIError(
                f"Unknown forecast kind: {kind}. Use 'hourly' or 'daily'.", 400
            )
        data = self._get("forecast", {"q": city})
        city_info = data.get("city") or {}
        raw_list = data.get("list") or []
        entries = [
            ForecastEntry(
                timestamp_utc=item.get("dt_txt", ""),
                temp_c=float((item.get("main") or {}).get("temp", 0.0)),
                description=((item.get("weather") or [{}])[0]).get(
                    "description", ""
                ),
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
        )


def _aggregate_daily(entries: list[ForecastEntry]) -> list[ForecastEntry]:
    by_date: dict[str, list[ForecastEntry]] = {}
    for entry in entries:
        date = entry.timestamp_utc.split(" ")[0] if entry.timestamp_utc else ""
        if not date:
            continue
        by_date.setdefault(date, []).append(entry)

    daily: list[ForecastEntry] = []
    for date, day_entries in by_date.items():
        noon = next(
            (e for e in day_entries if e.timestamp_utc.endswith("12:00:00")),
            None,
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
