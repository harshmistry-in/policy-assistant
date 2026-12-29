from typing import Literal

from pydantic import BaseModel, ConfigDict


class UpdateRoleRequest(BaseModel):
    role: Literal["admin", "employee"]

    model_config = ConfigDict(extra="forbid")
