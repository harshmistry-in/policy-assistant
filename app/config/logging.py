"""Console logs for local Uvicorn and hosted deployments."""

import logging
from contextvars import ContextVar

# One ID per request, even when FastAPI runs a service on a worker thread.
request_id = ContextVar("request_id", default="-")


def add_request_id(record):
    record.request_id = request_id.get()
    return True


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(add_request_id)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [%(request_id)s] %(name)s %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )

    # Configure only our application. Never enable HTTP wire debugging.
    logger = logging.getLogger("app")
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False
    # The middleware already logs requests without exposing URL query strings.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
