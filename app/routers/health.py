from fastapi import APIRouter

from app.dependencies import DB
from app.schemas.health import HealthResponse
from app.services.health import check_health

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["Health"])
def health_check(db: DB):
    return check_health(db=db)
