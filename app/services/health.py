import logging

from httpx import HTTPError
from postgrest import APIError
from supabase import Client

logger = logging.getLogger(__name__)


def check_health(db: Client) -> dict[str, str]:
    try:
        if db.rpc("health_check").execute().data == 1:
            return {"status": "ok", "database": "connected"}
        logger.warning("Unexpected health check result")
    except (APIError, HTTPError) as exc:
        logger.error("Database health check failed error=%s", type(exc).__name__)
    return {"status": "degraded", "database": "disconnected"}
