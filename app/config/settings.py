from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    app_name: str = "Company Policy Assistant"
    app_version: str = "0.1.0"
    supabase_url: HttpUrl
    supabase_publishable_key: SecretStr = Field(min_length=1)
    supabase_storage_bucket: str = "documents"
    max_upload_size_bytes: int = Field(4_000_000, gt=0, le=4_000_000)
    signed_url_expiry_seconds: int = Field(300, gt=0, le=300)

    gemini_api_key: SecretStr = Field(min_length=1)
    embedding_model: str = "gemini-embedding-2"
    flash_model: str = "gemini-3.8-flash"
    gemini_timeout: float = Field(25, gt=0)
    chunk_size: int = Field(1800, ge=100, le=6000)
    chunk_overlap: int = Field(180, ge=0)
    similarity_threshold: float = Field(0.45, ge=-1, le=1)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    @model_validator(mode="after")
    def validate_overlap(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
        return self


settings = Settings()
