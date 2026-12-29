from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client

from app.config.database import get_supabase_client
from app.services.auth import create_profile

# FastAPI shares this client only within the current request.
DB = Annotated[Client, Depends(get_supabase_client)]
security = HTTPBearer(auto_error=False)


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)],
) -> str:
    if not credentials:
        raise HTTPException(401, "Authentication required.")
    return credentials.credentials


AccessToken = Annotated[str, Depends(get_access_token)]


def get_current_user(db: DB, token: AccessToken) -> dict:
    response = db.auth.get_user(token)
    if not response or not response.user:
        raise HTTPException(401, "Invalid or expired token.")

    # Pass the verified user's identity to both the database and private storage.
    db.options.headers["Authorization"] = f"Bearer {token}"
    db.postgrest.auth(token)
    user = response.user
    profiles = db.table("profiles")
    rows = profiles.select("*").eq("id", str(user.id)).execute().data
    if not rows:
        # Auth can succeed even if the profile write failed. Retry after sign-in.
        name = (user.user_metadata or {}).get("name")
        if not isinstance(name, str) or not name.strip():
            name = "Employee"
        create_profile(db, user, name.strip()[:100])
        rows = profiles.select("*").eq("id", str(user.id)).execute().data
        if not rows:
            raise HTTPException(503, "Profile unavailable.")
    return rows[0]


CurrentUser = Annotated[dict, Depends(get_current_user)]


def get_current_admin(current_user: CurrentUser) -> dict:
    if current_user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")
    return current_user


Admin = Annotated[dict, Depends(get_current_admin)]
