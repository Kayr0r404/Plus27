"""Shared application errors.

Domain modules define their own errors by subclassing :class:`AppError` (usually via one of the
status mixins below). A global API exception handler can translate them into a consistent JSON
response shape such as ``{code, detail, request_id, fields}``.

Rules:
  * ``code`` is a stable, machine-readable string the frontend can switch on.
  * ``detail`` is a human-readable message. Do not put user input, ids, or emails in it.
  * ``fields`` is optional structured validation/context data (for example per-field errors).
"""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base class for application/domain errors."""

    status_code: int = 500
    code: str = "internal_error"
    detail: str = "Internal server error"

    def __init__(self, detail: str | None = None, *, fields: Any = None) -> None:
        self.detail = detail or self.__class__.detail
        self.fields = fields
        super().__init__(self.detail)


class NotFound(AppError):
    """Resource does not exist or is not visible to the caller."""

    status_code = 404
    code = "not_found"
    detail = "Not found."


class Conflict(AppError):
    """The request conflicts with current state."""

    status_code = 409
    code = "conflict"
    detail = "Conflict."


class Forbidden(AppError):
    """The caller is not allowed to perform this action."""

    status_code = 403
    code = "forbidden"
    detail = "Forbidden."


class ValidationFailed(AppError):
    """The request is semantically invalid."""

    status_code = 422
    code = "validation_failed"
    detail = "Validation failed."
