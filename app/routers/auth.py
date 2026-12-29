from fastapi import APIRouter, status

from app.dependencies import DB, AccessToken, CurrentUser
from app.schemas.auth import (
    ProfileResponse,
    RefreshTokenRequest,
    SignInRequest,
    SignUpRequest,
    SignUpResponse,
    TokenResponse,
    UpdateProfileRequest,
)
from app.services.auth import (
    refresh_access_token,
    signin_user,
    signout_user,
    signup_user,
    update_profile,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/signup", response_model=SignUpResponse, status_code=status.HTTP_201_CREATED)
def signup(db: DB, signup_request: SignUpRequest) -> SignUpResponse:
    return signup_user(db=db, signup_request=signup_request)


@router.post("/signin", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def signin(db: DB, signin_request: SignInRequest) -> TokenResponse:
    return signin_user(db=db, signin_request=signin_request)


@router.get("/me", response_model=ProfileResponse, status_code=status.HTTP_200_OK)
def get_profile(current_user: CurrentUser):
    return current_user


@router.patch("/me", response_model=ProfileResponse)
def update_me(payload: UpdateProfileRequest, current_user: CurrentUser, db: DB):
    return update_profile(db=db, user_id=current_user["id"], payload=payload)


@router.post("/refresh", response_model=TokenResponse)
def refresh(db: DB, payload: RefreshTokenRequest) -> TokenResponse:
    return refresh_access_token(db, payload)


@router.post("/signout", status_code=status.HTTP_204_NO_CONTENT)
def signout(user: CurrentUser, db: DB, access_token: AccessToken) -> None:
    signout_user(db, access_token)
