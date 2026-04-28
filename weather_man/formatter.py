"""Output formatters for weather data."""

from __future__ import annotations

import json
from dataclasses import asdict

from client import CurrentWeather, Forecast


def current_text(weather: CurrentWeather) -> str:
    location = f"{weather.city}, {weather.country}".strip(", ")
    feels_like_c = weather.feels_like_c
    return (
        f"Weather for {location}\n"
        f"  Condition : {weather.description}\n"
        f"  Temp      : {weather.temp_c:.1f}°C (feels {feels_like_c:.1f}°C)\n"
        f"  Humidity  : {weather.humidity}%\n"
        f"  Wind      : {weather.wind_mps:.1f} m/s"
    )


def current_json(weather: CurrentWeather) -> str:
    payload = {k: v for k, v in asdict(weather).items() if k != "raw"}
    return json.dumps(payload, indent=2)


def forecast_text(forecast: Forecast, kind: str) -> str:
    location = f"{forecast.city}, {forecast.country}".strip(", ")
    header = f"{kind.capitalize()} forecast for {location}"
    if not forecast.entries:
        return f"{header}\n  (no data)"

    lines = [header]
    for entry in forecast.entries:
        lines.append(
            f"  {entry.timestamp_utc:<19}  "
            f"{entry.temp_c:>5.1f}°C  "
            f"{entry.description:<22}  "
            f"humidity {entry.humidity}%  "
            f"wind {entry.wind_mps:.1f} m/s"
        )
    return "\n".join(lines)


def forecast_json(forecast: Forecast) -> str:
    payload = {
        "city": forecast.city,
        "country": forecast.country,
        "entries": [asdict(entry) for entry in forecast.entries],
    }
    return json.dumps(payload, indent=2)
