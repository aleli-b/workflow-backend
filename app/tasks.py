import uuid

from celery import shared_task

from app.services.executions import perform_execution
from app.services.stats import refresh_stats


@shared_task(name="executions.run")
def run_execution(execution_id: str) -> None:
    perform_execution(uuid.UUID(execution_id))


@shared_task(name="stats.refresh")
def refresh_pipeline_stats() -> None:
    refresh_stats()