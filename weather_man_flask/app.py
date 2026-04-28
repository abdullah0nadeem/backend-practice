"""Flask application factory and routes for weather_man_flask."""

from __future__ import annotations

import os
from typing import Any

from flask import Flask, jsonify, request
from werkzeug.security import generate_password_hash

from auth import AuthError, require_auth, require_self
from cache import TTLCache
from client import Forecast, OWMClient, WeatherAPIError
from config import Config, ConfigError
from users import UserStore, UserStoreError
from validators import (
    ValidationError,
    validate_email,
    validate_password,
    validate_username,
)

_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.join(_HERE, "data")
DEFAULT_USERS_FILE = os.path.join(DEFAULT_DATA_DIR, "users.json")
DEFAULT_LOOKUPS_FILE = os.path.join(DEFAULT_DATA_DIR, "lookups.json")


def create_app(config: Config | None = None) -> Flask:
    app = Flask(__name__)

    try:
        app.config["WEATHER_CONFIG"] = config or Config.from_env()
    except ConfigError as exc:
        raise RuntimeError(str(exc)) from exc

    weather_config: Config = app.config["WEATHER_CONFIG"]
    current_cache: TTLCache[dict[str, Any]] = TTLCache(
        weather_config.cache_ttl_seconds
    )
    forecast_cache: TTLCache[dict[str, Any]] = TTLCache(
        weather_config.cache_ttl_seconds
    )

    users_file = os.environ.get("USERS_FILE", DEFAULT_USERS_FILE)
    lookups_file = os.environ.get("LOOKUPS_FILE", DEFAULT_LOOKUPS_FILE)
    user_store = UserStore(users_file, lookups_file)

    app.config["CURRENT_CACHE"] = current_cache
    app.config["FORECAST_CACHE"] = forecast_cache
    app.config["USER_STORE"] = user_store

    _register_routes(
        app, weather_config, current_cache, forecast_cache, user_store
    )
    _register_error_handlers(app)
    return app


def _register_routes(
    app: Flask,
    weather_config: Config,
    current_cache: TTLCache[dict[str, Any]],
    forecast_cache: TTLCache[dict[str, Any]],
    user_store: UserStore,
) -> None:
    @app.get("/")
    def root() -> Any:
        return jsonify(
            {
                "service": "weather_man_flask",
                "routes": [
                    "GET /",
                    "GET /health",
                    "GET /weather/<city>?username=<optional>",
                    (
                        "GET /forecast/<city>"
                        "?type=hourly|daily&username=<optional>"
                    ),
                    "GET /cache/stats",
                    "DELETE /cache",
                    "POST /users",
                    "GET /users  (auth)",
                    "GET /users/<username>  (auth)",
                    "PUT /users/<username>  (auth, self)",
                    "DELETE /users/<username>  (auth, self)",
                    "GET /users/<username>/lookups  (auth, self)",
                ],
            }
        )

    @app.get("/health")
    def health() -> Any:
        return jsonify({"status": "ok"})

    @app.get("/weather/<city>")
    def get_current(city: str) -> Any:
        key = _normalize_city(city)
        if not key:
            raise WeatherAPIError("City must not be empty.", 400)

        cached = current_cache.get(key)
        if cached is not None:
            payload = cached
            from_cache = True
        else:
            with OWMClient(weather_config) as client:
                weather = client.current(key)
            payload = weather.to_dict()
            current_cache.set(key, payload)
            from_cache = False

        _maybe_log_lookup(user_store, kind="current", city=key)
        return jsonify({"cached": from_cache, "data": payload})

    @app.get("/forecast/<city>")
    def get_forecast(city: str) -> Any:
        key = _normalize_city(city)
        if not key:
            raise WeatherAPIError("City must not be empty.", 400)

        forecast_kind = (request.args.get("type") or "hourly").strip().lower()
        if forecast_kind not in {"hourly", "daily"}:
            raise WeatherAPIError(
                "Invalid 'type'. Use 'hourly' or 'daily'.", 400
            )

        cache_key = f"{key}::{forecast_kind}"
        cached = forecast_cache.get(cache_key)
        if cached is not None:
            payload = cached
            from_cache = True
        else:
            with OWMClient(weather_config) as client:
                result: Forecast = client.forecast(key, forecast_kind)
            payload = result.to_dict()
            forecast_cache.set(cache_key, payload)
            from_cache = False

        _maybe_log_lookup(
            user_store, kind="forecast", city=key, forecast_type=forecast_kind
        )
        return jsonify({"cached": from_cache, "data": payload})

    @app.get("/cache/stats")
    def cache_stats() -> Any:
        return jsonify(
            {
                "current": current_cache.stats(),
                "forecast": forecast_cache.stats(),
            }
        )

    @app.delete("/cache")
    def cache_clear() -> Any:
        current_cache.clear()
        forecast_cache.clear()
        return jsonify({"cleared": True})

    @app.post("/users")
    def create_user() -> Any:
        body = request.get_json(silent=True) or {}
        username = validate_username(body.get("username"))
        email = validate_email(body.get("email"))
        password = validate_password(body.get("password"))
        password_hash = generate_password_hash(password)
        record = user_store.create_user(username, email, password_hash)
        return jsonify({"data": record}), 201

    @app.get("/users")
    @require_auth
    def list_users() -> Any:
        return jsonify({"data": user_store.list_users()})

    @app.get("/users/<username>")
    @require_auth
    def get_user(username: str) -> Any:
        return jsonify({"data": user_store.get_user(username)})

    @app.put("/users/<username>")
    @require_self
    def update_user(username: str) -> Any:
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict) or not body:
            raise ValidationError(
                "Request body must be a non-empty JSON object."
            )

        email = validate_email(body["email"]) if "email" in body else None
        password_hash = (
            generate_password_hash(validate_password(body["password"]))
            if "password" in body
            else None
        )
        if email is None and password_hash is None:
            raise ValidationError(
                "Provide 'email' and/or 'password' to update."
            )

        record = user_store.update_user(
            username, email=email, password_hash=password_hash
        )
        return jsonify({"data": record})

    @app.delete("/users/<username>")
    @require_self
    def delete_user(username: str) -> Any:
        user_store.delete_user(username)
        return jsonify({"deleted": username})

    @app.get("/users/<username>/lookups")
    @require_self
    def list_lookups(username: str) -> Any:
        return jsonify({"data": user_store.list_lookups(username)})


def _maybe_log_lookup(user_store: UserStore, **entry: Any) -> None:
    """Append lookup to user history when 'username' query arg present."""
    raw = request.args.get("username")
    if not raw:
        return
    username = raw.strip()
    if not username:
        return
    try:
        user_store.append_lookup(username, entry)
    except UserStoreError:
        # Unknown username - silently skip; weather route stays open.
        return


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(WeatherAPIError)
    def handle_weather_error(exc: WeatherAPIError) -> Any:
        response = jsonify({"error": str(exc)})
        response.status_code = exc.status_code
        return response

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError) -> Any:
        response = jsonify({"error": str(exc)})
        response.status_code = exc.status_code
        return response

    @app.errorhandler(UserStoreError)
    def handle_user_store_error(exc: UserStoreError) -> Any:
        response = jsonify({"error": str(exc)})
        response.status_code = exc.status_code
        return response

    @app.errorhandler(AuthError)
    def handle_auth_error(exc: AuthError) -> Any:
        response = jsonify({"error": str(exc)})
        response.status_code = exc.status_code
        if exc.www_authenticate:
            response.headers["WWW-Authenticate"] = exc.www_authenticate
        return response

    @app.errorhandler(404)
    def handle_not_found(_: Any) -> Any:
        return jsonify({"error": "Not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_: Any) -> Any:
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def handle_internal(_: Any) -> Any:
        return jsonify({"error": "Internal server error."}), 500


def _normalize_city(raw: str) -> str:
    return (raw or "").strip()
