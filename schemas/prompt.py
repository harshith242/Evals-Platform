from datetime import datetime

from pydantic import BaseModel, ConfigDict

from model_config import DEFAULT_MODEL


class PromptOptimizeRequest(BaseModel):
    original_prompt: str
    judge_model: str = DEFAULT_MODEL


class PromptOptimizeStartResponse(BaseModel):
    workflow_id: str
    run_id: str


class PromptVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    original_prompt: str
    optimized_prompt: str
    source_model: str
    created_at: datetime
