"""Field validators for user records."""

from __future__ import annotations

import re

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PASSWORD_MIN_LENGTH = 8


class ValidationError(Exception):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_username(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("username must be a string.")
    cleaned = value.strip()
    if not USERNAME_PATTERN.match(cleaned):
        raise ValidationError(
            "username must be 3-32 chars; allowed: letters, digits, "
            "'_', '.', '-'."
        )
    return cleaned


def validate_email(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("email must be a string.")
    cleaned = value.strip().lower()
    if not EMAIL_PATTERN.match(cleaned):
        raise ValidationError("email is not a valid address.")
    return cleaned


def validate_password(value: object) -> str:
    if not isinstance(value, str):
        raise ValidationError("password must be a string.")
    if len(value) < PASSWORD_MIN_LENGTH:
        raise ValidationError(
            f"password must be at least {PASSWORD_MIN_LENGTH} characters."
        )
    return value
