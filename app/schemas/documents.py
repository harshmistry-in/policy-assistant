from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Category = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
DocumentStatus = Literal["processing", "ready", "failed"]


class DocumentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Title | None = None
    category: Category | None = None

    @model_validator(mode="after")
    def require_update(self):
        if not self.title and not self.category:
            raise ValueError("Provide a title or category.")
        return self
