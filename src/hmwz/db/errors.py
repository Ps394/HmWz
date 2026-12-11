"""Translate SQLAlchemy errors into stable database-domain exceptions."""

from __future__ import annotations

import sqlite3

DatabaseError = sqlite3.Error
OperationalError = sqlite3.OperationalError
IntegrityError = sqlite3.IntegrityError
UniqueViolation = sqlite3.IntegrityError


def is_unique_violation(error: BaseException) -> bool:
    """Return whether an exception originated from a unique-key conflict."""
    original = getattr(error, "orig", error)
    sqlite_code = getattr(original, "sqlite_errorcode", None)
    if sqlite_code in {1555, 2067}:
        return True
    sqlstate = getattr(original, "sqlstate", None)
    if sqlstate == "23505":
        return True
    message = str(original).lower()
    return "unique constraint failed" in message or "duplicate key" in message
