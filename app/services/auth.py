from fastapi import HTTPException
from supabase import Client
from supabase_auth.types import Session

from app.schemas.auth import (
    ProfileResponse,
    RefreshTokenRequest,
    SignInRequest,
    SignUpRequest,
    SignUpResponse,
    TokenResponse,
    UpdateProfileRequest,
)


def create_profile(db: Client, user, name: str) -> None:
    # Only insert the signed-in user's details. The role defaults to employee.
    profile = {"id": str(user.id), "email": user.email, "name": name}
    # If two requests arrive together, keep the first profile unchanged.
    db.table("profiles").upsert(profile, on_conflict="id", ignore_duplicates=True).execute()


def signup_user(db: Client, signup_request: SignUpRequest) -> SignUpResponse:
    # Step 1. Let Supabase Auth handle the password.
    response = db.auth.sign_up(
        {
            "email": signup_request.email,
            "password": signup_request.password.get_secret_value(),
            "options": {"data": {"name": signup_request.name}},
        }
    )
    if not response.user or not response.session:
        raise HTTPException(503, "Signup session unavailable.")
    # Step 2. Use the new user's token to create their own profile.
    db.postgrest.auth(response.session.access_token)
    create_profile(db, response.user, signup_request.name)
    return SignUpResponse(
        id=response.user.id, name=signup_request.name, email=response.user.email, role="employee"
    )


def build_token_response(session: Session | None) -> TokenResponse:
    if not session:
        raise HTTPException(503, "Authentication session unavailable.")
    return TokenResponse.model_validate(session, from_attributes=True)


def signin_user(db: Client, signin_request: SignInRequest) -> TokenResponse:
    response = db.auth.sign_in_with_password(
        {
            "email": signin_request.email,
            "password": signin_request.password.get_secret_value(),
        }
    )
    return build_token_response(response.session)


def refresh_access_token(db: Client, payload: RefreshTokenRequest) -> TokenResponse:
    response = db.auth.refresh_session(payload.refresh_token.get_secret_value())
    return build_token_response(response.session)


def signout_user(db: Client, access_token: str) -> None:
    # Revoke the session identified by this request's bearer token.
    db.auth.admin.sign_out(jwt=access_token, scope="local")


def update_profile(db: Client, user_id: str, payload: UpdateProfileRequest) -> ProfileResponse:
    rows = db.table("profiles").update({"name": payload.name}).eq("id", user_id).execute().data
    if not rows:
        raise HTTPException(404, "User profile not found.")
    return ProfileResponse.model_validate(rows[0])
