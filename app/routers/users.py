from uuid import UUID

from fastapi import APIRouter, Query, status

from app.dependencies import DB, Admin
from app.schemas.auth import ProfileResponse
from app.schemas.users import UpdateRoleRequest
from app.services.users import list_users, update_user_role

router = APIRouter(prefix="/api/v1/users", tags=["Users"])


@router.get(
    "",
    response_model=list[ProfileResponse],
    status_code=status.HTTP_200_OK,
    summary="List all users",
)
def get_users(
    db: DB,
    admin: Admin,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
):
    return list_users(db=db, page=page, page_size=page_size)


@router.patch(
    "/{id}/role",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Update user role",
)
def change_user_role(id: UUID, payload: UpdateRoleRequest, db: DB, admin: Admin):
    return update_user_role(db=db, user_id=id, admin_id=admin["id"], payload=payload)
