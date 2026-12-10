import uuid

from celery import shared_task

from app.services.executions import perform_execution


@shared_task(name="executions.run")
def run_execution(execution_id: str) -> None:
    perform_execution(uuid.UUID(execution_id))