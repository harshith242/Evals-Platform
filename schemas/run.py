from pydantic import BaseModel, ConfigDict, Field

from model_config import DEFAULT_MODEL
from datetime import datetime


class RunConfig(BaseModel):
    tool_ids: list[str] = Field(default_factory=list)
    max_iterations: int = 5
    semantic_threshold: float = 0.82
    temperature: float = 0.7
    top_p: float = 1.0
    num_predict: int = 1024
    stop_sequences: list[str] = Field(default_factory=list)
    judge_model: str = ""
    judge_prompt: str = ""
    judge_pass_threshold: float = 0.5
    notes: str = ""


class RunCreate(BaseModel):
    dataset_id: str
    model_name: str = DEFAULT_MODEL
    eval_type: str = "exact_match"
    prompt_template: str = ""
    config: RunConfig = Field(default_factory=RunConfig)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    model_name: str
    eval_type: str
    prompt_template: str
    status: str
    processed_items: int
    total_items: int
    config: dict
    created_at: datetime
    updated_at: datetime


class RunProgress(BaseModel):
    total: int
    processed: int
    passed: int
    status: str
