from pydantic import BaseModel, Field


class ScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    cron: str = Field(min_length=1)
    dataset_id: str
    model_name: str = "ministral-3:14b"
    eval_type: str = "exact_match"
    prompt_template: str = ""
    config: dict = Field(default_factory=dict)


class ScheduleOut(BaseModel):
    schedule_id: str
    cron: str
    run_id: str
