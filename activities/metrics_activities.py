from temporalio import activity
from sqlalchemy import func, select

from db.models import EvalResult, EvalRun, Metric
from db.session import SessionLocal


@activity.defn
def finalize_run_status(run_id: str, status: str) -> None:
    db = SessionLocal()
    try:
        run = db.get(EvalRun, run_id)
        if run is None:
            return
        run.status = status
        db.commit()
    finally:
        db.close()


@activity.defn
def compute_metrics(run_id: str) -> None:
    db = SessionLocal()
    try:
        total = db.query(func.count(EvalResult.id)).filter(EvalResult.run_id == run_id).scalar() or 0
        passed = db.query(func.count(EvalResult.id)).filter(EvalResult.run_id == run_id, EvalResult.passed == True).scalar() or 0
        failed = total - passed
        
        avg_score = None
        if total > 0:
            avg_score = db.query(func.avg(EvalResult.score)).filter(EvalResult.run_id == run_id).scalar()

        accuracy = (passed / total) if total else 0.0
        metric = db.execute(select(Metric).where(Metric.run_id == run_id)).scalar_one_or_none()
        if metric is None:
            metric = Metric(run_id=run_id)
            db.add(metric)

        metric.accuracy = accuracy
        metric.pass_rate = accuracy
        metric.avg_score = avg_score
        metric.total_items = total
        metric.passed_items = passed
        metric.failed_items = failed
        db.commit()
    finally:
        db.close()
