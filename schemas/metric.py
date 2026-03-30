from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: str
    accuracy: float
    pass_rate: float
    avg_score: float | None
    total_items: int
    passed_items: int
    failed_items: int
    created_at: datetime
