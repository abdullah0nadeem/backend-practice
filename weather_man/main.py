"""CLI entry for weather_man."""

from __future__ import annotations

import argparse
import sys

from client import OWMClient, WeatherAPIError
from config import Config, ConfigError
from formatter import current_json, current_text, forecast_json, forecast_text


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="weather_man",
        description="CLI weather client powered by OpenWeatherMap (metric units).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    current = sub.add_parser("current", help="Show current weather for a city.")
    current.add_argument("city", help="City name, e.g. 'London' or 'London,GB'.")
    current.add_argument("--json", action="store_true", help="Emit JSON instead of plain text.")

    forecast = sub.add_parser("forecast", help="Show forecast for a city.")
    forecast.add_argument("city", help="City name, e.g. 'London' or 'London,GB'.")
    forecast.add_argument(
        "--type",
        choices=("hourly", "daily"),
        default="hourly",
        help="Forecast granularity. 'hourly' = 3-hour slots; 'daily' = one entry per day.",
    )
    forecast.add_argument("--json", action="store_true", help="Emit JSON instead of plain text.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        config = Config.from_env()
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2

    try:
        with OWMClient(config) as client:
            if args.command == "current":
                weather = client.current(args.city)
                print(current_json(weather) if args.json else current_text(weather))
                return 0

            if args.command == "forecast":
                forecast = client.forecast(args.city, args.type)
                if args.json:
                    print(forecast_json(forecast))
                else:
                    print(forecast_text(forecast, args.type))
                return 0
    except WeatherAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
