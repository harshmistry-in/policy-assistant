from typing import Annotated
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    StringConstraints,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class SignUpRequest(BaseModel):
    name: Name
    email: EmailStr = Field(..., description="The user's email address")
    password: SecretStr = Field(min_length=8, description="The user's password")


class SignUpResponse(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    role: str


class SignInRequest(BaseModel):
    email: EmailStr
    password: SecretStr


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    expires_at: int | None = None


class ProfileResponse(BaseModel):
    id: UUID
    name: str
    email: EmailStr
    role: str
    created_at: str


class UpdateProfileRequest(BaseModel):
    name: Name

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class RefreshTokenRequest(BaseModel):
    refresh_token: SecretStr = Field(min_length=1)
