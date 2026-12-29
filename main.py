import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config.logging import configure_logging, request_id
from app.config.settings import settings
from app.errors import error_body, handle_error, register_errors
from app.routers import auth, chat, documents, health, users

configure_logging(settings.log_level)
logger = logging.getLogger("app.http")

app = FastAPI(title=settings.app_name, version=settings.app_version)
register_errors(app)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.middleware("http")
async def log_request(request, call_next):
    started = perf_counter()
    token = request_id.set(uuid4().hex[:12])
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            # Keep unexpected exception messages and credentials out of server traces.
            response = await handle_error(request, exc)

        if response.status_code == 413:
            response = JSONResponse(
                error_body(413, "Upload exceeds the request size limit."), status_code=413
            )

        response.headers["X-Request-ID"] = request_id.get()
        # Log the route template, never the caller's URL, headers or body.
        route = getattr(request.scope.get("route"), "path", "<unmatched>")
        status = response.status_code
        level = (
            logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        )
        logger.log(
            level,
            "%s %s status=%d duration_ms=%.1f error=%s",
            request.method,
            route,
            status,
            (perf_counter() - started) * 1000,
            getattr(request.state, "error_type", "-"),
        )
        return response
    finally:
        request_id.reset(token)
