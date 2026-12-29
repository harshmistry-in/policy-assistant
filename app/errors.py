"""One place to translate internal errors into the practical's public format."""

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from httpx import HTTPError
from postgrest import APIError
from starlette.exceptions import HTTPException
from storage3.utils import StorageException
from supabase_auth.errors import (
    AuthApiError,
    AuthError,
    AuthRetryableError,
    AuthWeakPasswordError,
)

DATABASE_ERRORS = {
    "PGRST301": (401, "Invalid or expired token."),
    "PGRST303": (401, "Invalid or expired token."),
    "42501": (403, "Permission denied."),
    "PT403": (403, "Administrator access required."),
    "PT404": (404, "User not found."),
    "PT422": (422, "Invalid user role."),
    "23505": (409, "Duplicate record."),
}
CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "REQUEST_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}


def error_body(status, message):
    code = CODES.get(status, "REQUEST_FAILED")
    if message == "Document not found.":
        code = "DOCUMENT_NOT_FOUND"
    return {"error": {"code": code, "message": message}}


def translate(exc):
    if isinstance(exc, HTTPException):
        return exc.status_code, exc.detail
    if isinstance(exc, RequestValidationError):
        # Validation inputs may contain passwords. Return the field name only.
        field = exc.errors()[0]["loc"][-1]
        return 422, f"Invalid or missing field: {field}."
    if isinstance(exc, APIError):
        return DATABASE_ERRORS.get(exc.code, (503, "Database request failed."))
    if isinstance(exc, AuthWeakPasswordError):
        return 400, "Password does not meet requirements."
    if isinstance(exc, AuthApiError):
        if exc.code in {"email_exists", "user_already_exists"}:
            return 409, "User with this email already exists."
        if exc.status == 429:
            return 429, "Too many requests."
        if exc.code == "invalid_credentials":
            return 401, "Invalid email or password."
        if exc.status >= 500:
            return 503, "Authentication unavailable."
    if isinstance(exc, AuthError) and not isinstance(exc, AuthRetryableError):
        return 401, "Invalid or expired credentials."
    return 503, "Service temporarily unavailable."


async def handle_error(request, exc):
    request.state.error_type = type(exc).__name__
    status, message = translate(exc)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else {}
    return JSONResponse(error_body(status, message), status_code=status, headers=headers)


def register_errors(app):
    for error in (
        HTTPException,
        RequestValidationError,
        APIError,
        AuthError,
        HTTPError,
        StorageException,
        Exception,
    ):
        app.add_exception_handler(error, handle_error)
