from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Metric
from db.session import get_db
from schemas.metric import MetricOut

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.get("/{run_id}", response_model=MetricOut)
def get_metrics(run_id: str, db: Session = Depends(get_db)) -> MetricOut:
    metric = db.execute(select(Metric).where(Metric.run_id == run_id)).scalar_one_or_none()
    if metric is None:
        raise HTTPException(status_code=404, detail="Metrics not found for run")
    return MetricOut.model_validate(metric)
