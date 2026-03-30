from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ToolCreate(BaseModel):
    name: str
    description: str | None = None
    execution_type: str = Field(pattern="^(python|webhook)$")
    json_schema: dict = Field(default_factory=dict)
    python_code: str | None = None
    webhook_url: HttpUrl | None = None
    requirements: str | None = None
    dataset_id: str | None = None


class ToolUpdate(BaseModel):
    description: str | None = None
    json_schema: dict | None = None
    python_code: str | None = None
    webhook_url: HttpUrl | None = None
    requirements: str | None = None
    dataset_id: str | None = None


class ToolOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    execution_type: str
    json_schema: dict
    python_code: str | None
    webhook_url: str | None
    requirements: str | None
    dataset_id: str | None
    created_at: datetime
    updated_at: datetime
