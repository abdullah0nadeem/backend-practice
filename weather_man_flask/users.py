"""JSON-file backed user store + lookup history.

Single-process / single-worker assumption. Each call reads then
writes the file (no in-memory cache). Atomic write via temp + rename.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Any


class UserStoreError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_json(path: str, payload: Any) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


def _read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise UserStoreError(
            f"Corrupted store file '{path}': {exc}", 500
        ) from exc


class UserStore:
    """User record CRUD + per-user lookup log persisted to JSON files."""

    def __init__(self, users_path: str, lookups_path: str) -> None:
        self._users_path = users_path
        self._lookups_path = lookups_path

    def _load_users(self) -> dict[str, dict[str, Any]]:
        data = _read_json(self._users_path, {})
        if not isinstance(data, dict):
            raise UserStoreError(
                f"Users file '{self._users_path}' must contain a JSON object.",
                500,
            )
        return data

    def _save_users(self, users: dict[str, dict[str, Any]]) -> None:
        _atomic_write_json(self._users_path, users)

    def _load_lookups(self) -> dict[str, list[dict[str, Any]]]:
        data = _read_json(self._lookups_path, {})
        if not isinstance(data, dict):
            path = self._lookups_path
            raise UserStoreError(
                f"Lookups file '{path}' must contain a JSON object.",
                500,
            )
        return data

    def _save_lookups(self, lookups: dict[str, list[dict[str, Any]]]) -> None:
        _atomic_write_json(self._lookups_path, lookups)

    def list_users(self) -> list[dict[str, Any]]:
        users = self._load_users()
        return [_public_user(record) for record in users.values()]

    def get_user(self, username: str) -> dict[str, Any]:
        users = self._load_users()
        record = users.get(username)
        if record is None:
            raise UserStoreError(f"User '{username}' not found.", 404)
        return _public_user(record)

    def get_user_record(self, username: str) -> dict[str, Any] | None:
        return self._load_users().get(username)

    def create_user(
        self, username: str, email: str, password_hash: str
    ) -> dict[str, Any]:
        users = self._load_users()
        if username in users:
            raise UserStoreError(f"Username '{username}' already exists.", 409)
        if any(record.get("email") == email for record in users.values()):
            raise UserStoreError(f"Email '{email}' already in use.", 409)
        record = {
            "username": username,
            "email": email,
            "password_hash": password_hash,
            "created_at": _now_iso(),
        }
        users[username] = record
        self._save_users(users)
        return _public_user(record)

    def update_user(
        self,
        username: str,
        email: str | None = None,
        password_hash: str | None = None,
    ) -> dict[str, Any]:
        users = self._load_users()
        record = users.get(username)
        if record is None:
            raise UserStoreError(f"User '{username}' not found.", 404)

        updated = dict(record)
        if email is not None:
            collision = next(
                (
                    other_name
                    for other_name, other in users.items()
                    if other_name != username and other.get("email") == email
                ),
                None,
            )
            if collision is not None:
                raise UserStoreError(f"Email '{email}' already in use.", 409)
            updated["email"] = email
        if password_hash is not None:
            updated["password_hash"] = password_hash

        users[username] = updated
        self._save_users(users)
        return _public_user(updated)

    def delete_user(self, username: str) -> None:
        users = self._load_users()
        if username not in users:
            raise UserStoreError(f"User '{username}' not found.", 404)
        del users[username]
        self._save_users(users)

        lookups = self._load_lookups()
        if username in lookups:
            del lookups[username]
            self._save_lookups(lookups)

    def append_lookup(self, username: str, entry: dict[str, Any]) -> None:
        users = self._load_users()
        if username not in users:
            raise UserStoreError(f"User '{username}' not found.", 404)
        lookups = self._load_lookups()
        history = list(lookups.get(username, []))
        history.append({**entry, "timestamp": _now_iso()})
        lookups[username] = history
        self._save_lookups(lookups)

    def list_lookups(self, username: str) -> list[dict[str, Any]]:
        users = self._load_users()
        if username not in users:
            raise UserStoreError(f"User '{username}' not found.", 404)
        lookups = self._load_lookups()
        return list(lookups.get(username, []))


def _public_user(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "username": record.get("username"),
        "email": record.get("email"),
        "created_at": record.get("created_at"),
    }
