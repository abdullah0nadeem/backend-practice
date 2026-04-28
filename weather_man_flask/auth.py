"""HTTP Basic authentication helpers."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import current_app, g, request
from werkzeug.security import check_password_hash

from users import UserStore, UserStoreError


class AuthError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 401,
        www_authenticate: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.www_authenticate = www_authenticate


def _store() -> UserStore:
    store = current_app.config.get("USER_STORE")
    if not isinstance(store, UserStore):
        raise RuntimeError("USER_STORE is not configured on app.config.")
    return store


def authenticate() -> dict[str, Any]:
    """Validate HTTP Basic credentials and return the user record."""
    auth = request.authorization
    if (
        auth is None
        or auth.type != "basic"
        or not auth.username
        or not auth.password
    ):
        raise AuthError(
            "Missing or invalid Basic auth credentials.",
            401,
            'Basic realm="weather_man_flask"',
        )

    try:
        record = _store().get_user_record(auth.username)
    except UserStoreError as exc:
        raise AuthError(str(exc), exc.status_code) from exc

    if record is None or not check_password_hash(
        record.get("password_hash", ""), auth.password
    ):
        raise AuthError(
            "Invalid username or password.",
            401,
            'Basic realm="weather_man_flask"',
        )
    return record


def require_auth(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        g.current_user = authenticate()
        return view(*args, **kwargs)

    return wrapped


def require_self(view: Callable[..., Any]) -> Callable[..., Any]:
    """Auth required AND path <username> must match the authenticated user."""

    @wraps(view)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        record = authenticate()
        g.current_user = record
        path_username = kwargs.get("username")
        if path_username is not None and path_username != record.get(
            "username"
        ):
            raise AuthError("Operation only allowed on your own account.", 403)
        return view(*args, **kwargs)

    return wrapped
