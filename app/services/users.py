from uuid import UUID

from fastapi import HTTPException
from supabase import Client

from app.schemas.auth import ProfileResponse
from app.schemas.users import UpdateRoleRequest


def list_users(db: Client, page: int, page_size: int) -> list[dict]:
    start = (page - 1) * page_size
    # Supabase includes both ends of the range.
    return (
        db.table("profiles")
        .select("*")
        .order("created_at", desc=True)
        .order("id")
        .range(start, start + page_size - 1)
        .execute()
        .data
    )


def update_user_role(
    db: Client, user_id: UUID, admin_id: str, payload: UpdateRoleRequest
) -> ProfileResponse:
    if str(user_id) == str(admin_id) and payload.role == "employee":
        raise HTTPException(403, "You cannot demote yourself.")

    # SQL checks the caller again, even if someone calls the RPC directly.
    result = db.rpc(
        "change_user_role", {"p_user_id": str(user_id), "p_role": payload.role}
    ).execute()
    return ProfileResponse.model_validate(result.data)
