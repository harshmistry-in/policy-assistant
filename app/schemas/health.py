from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., description="The health status of the application")
    database: str = Field(..., description="The health status of the database connection")
