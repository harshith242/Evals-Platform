from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    item_index: int
    input_text: str
    expected_output: str | None
    model_output: str
    score: float
    passed: bool
    trace: dict
    created_at: datetime
