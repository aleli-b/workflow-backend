import time
import threading
import uuid
from datetime import datetime, timezone, timedelta

from flask import current_app

from app.extensions import db, socketio
from app.models import Edge, Execution, ExecutionLog, Node, NodeExecution, Pipeline
from app.services.errors import ServiceError, ValidationError, NotFoundError, ConflictError
from app.services.handlers import (
    HandlerError,
    RunContext,
    run_handler,
    run_options,
    validate_config,
)

from app.services.pipelines import get_owned_pipeline
from app.utils.executions import topological_sort

STALE_AFTER = timedelta(minutes=15)
RETRY_BASE_SECONDS = 1
RETRY_MAX_SECONDS = 10


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def execution_room(execution_id) -> str:
    return f"execution:{execution_id}"


def _emit(execution_id: uuid.UUID, event: str, payload: dict) -> None:
    # Socket delivery is best-effort; the DB is the source of truth.
    try:
        socketio.emit(
            event,
            {"execution_id": str(execution_id), **payload},
            to=execution_room(execution_id),
        )
    except Exception:
        current_app.logger.exception("emit %s failed for %s", event, execution_id)


def _plan(pipeline_id: uuid.UUID) -> list[Node]:
    nodes = {
        n.id: n
        for n in db.session.scalars(
            db.select(Node).where(Node.pipeline_id == pipeline_id)
        )
    }
    if not nodes:
        raise ValidationError("pipeline has no nodes")

    pairs = db.session.execute(
        db.select(Edge.source_node_id, Edge.target_node_id).where(
            Edge.pipeline_id == pipeline_id
        )
    ).all()
    order = topological_sort(nodes.keys(), pairs)

    for node_id in order:
        node = nodes[node_id]
        try:
            validate_config(node.type, node.config)
        except ValidationError as e:
            raise ValidationError(f"node '{node.label}': {e}")
    return [nodes[i] for i in order]


def _log(execution_id: uuid.UUID, node_id: uuid.UUID | None, level: str, message: str) -> None:
    log = ExecutionLog(
        execution_id=execution_id, node_id=node_id, level=level, message=message
    )
    db.session.add(log)
    db.session.commit()
    _emit(execution_id, "log", {"log": log.to_dict()})


def _call_handler(execution_id: uuid.UUID, node: Node, timeout: float) -> dict:
    app = current_app._get_current_object()
    node_id, node_type, config = node.id, node.type, dict(node.config)
    stopped = threading.Event()
    result: dict = {}

    def log(level: str, message: str) -> None:
        if not stopped.is_set():
            _log(execution_id, node_id, level, message)

    def target() -> None:
        with app.app_context():
            try:
                result["output"] = run_handler(node_type, config, RunContext(log=log))
            except Exception as e:
                result["error"] = e

    worker = threading.Thread(target=target, daemon=True, name=f"node-{node_id}")
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        # Threads can't be killed; the handler finishes on its own and is ignored.
        stopped.set()
        raise HandlerError(f"timed out after {timeout:g}s", retryable=True)
    if "error" in result:
        raise result["error"]
    return result["output"]


def _run_attempt(
    execution: Execution, node: Node, attempt: int, timeout: float
) -> tuple[NodeExecution, bool]:
    node_exec = NodeExecution(
        execution_id=execution.id,
        node_id=node.id,
        attempt_number=attempt,
        status="started",
        started_at=_utcnow(),
    )
    db.session.add(node_exec)
    db.session.commit()
    _emit(execution.id, "node_started", {"node_execution": node_exec.to_dict()})

    started = time.monotonic()
    retryable = False
    try:
        node_exec.output_data = _call_handler(execution.id, node, timeout)
        node_exec.status = "success"
    except HandlerError as e:
        node_exec.status = "failed"
        node_exec.error_message = str(e)
        node_exec.output_data = e.output
        retryable = e.retryable
    except Exception:
        db.session.rollback()
        current_app.logger.exception("node %s crashed", node.id)
        node_exec.status = "failed"
        node_exec.error_message = "internal error"

    node_exec.finished_at = _utcnow()
    node_exec.duration_ms = int((time.monotonic() - started) * 1000)
    db.session.commit()
    _emit(execution.id, "node_finished", {"node_execution": node_exec.to_dict()})

    _log(
        execution.id,
        node.id,
        "info" if node_exec.status == "success" else "error",
        f"{node.label}: {node_exec.status}"
        + (f" (attempt {attempt})" if attempt > 1 else "")
        + (f" ({node_exec.error_message})" if node_exec.error_message else ""),
    )
    return node_exec, retryable


def _run_node(execution: Execution, node: Node) -> bool:
    options = run_options(node.type, node.config)
    attempts = options.retries + 1
    for attempt in range(1, attempts + 1):
        node_exec, retryable = _run_attempt(execution, node, attempt, options.timeout)
        if node_exec.status == "success":
            return True
        if not retryable or attempt == attempts:
            return False
        wait = min(RETRY_BASE_SECONDS * 2 ** (attempt - 1), RETRY_MAX_SECONDS)
        _log(
            execution.id,
            node.id,
            "warning",
            f"{node.label}: retrying in {wait:g}s (attempt {attempt + 1} of {attempts})",
        )
        time.sleep(wait)
    return False


def _record_skipped(execution: Execution, node: Node) -> None:
    now = _utcnow()
    skipped = NodeExecution(
        execution_id=execution.id,
        node_id=node.id,
        status="skipped",
        started_at=now,
        finished_at=now,
        duration_ms=0,
    )
    db.session.add(skipped)
    db.session.commit()
    _emit(execution.id, "node_finished", {"node_execution": skipped.to_dict()})


def _finish(execution: Execution, status: str, error: str | None = None) -> None:
    execution.status = status
    execution.finished_at = _utcnow()
    if error:
        execution.meta = {"error": error}
    db.session.commit()
    _emit(execution.id, "execution_done", {"execution": execution.to_dict()})


def _fail_execution(execution_id: uuid.UUID, message: str) -> None:
    db.session.rollback()
    execution = db.session.get(Execution, execution_id)
    if execution is None or execution.status in ("success", "failed"):
        return
    _finish(execution, "failed", message)


def perform_execution(execution_id: uuid.UUID) -> None:
    try:
        execute_execution(execution_id)
    except Exception:
        current_app.logger.exception("execution %s crashed", execution_id)
        _fail_execution(execution_id, "internal error")


def create_execution(user_id: uuid.UUID, pipeline_id: uuid.UUID) -> Execution:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    _plan(pipeline.id)

    db.session.execute(
        db.update(Execution)
        .where(
            Execution.pipeline_id == pipeline.id,
            Execution.status.in_(("pending", "running")),
            Execution.created_at <= _utcnow() - STALE_AFTER,
        )
        .values(status="failed", finished_at=_utcnow(), meta={"error": "abandoned"})
    )

    active = db.session.scalar(
        db.select(Execution.id)
        .where(
            Execution.pipeline_id == pipeline.id,
            Execution.status.in_(("pending", "running")),
            Execution.created_at > _utcnow() - STALE_AFTER,
        )
        .limit(1)
    )
    if active:
        raise ConflictError("pipeline is already running")

    execution = Execution(
        pipeline_id=pipeline.id, triggered_by=user_id, status="pending"
    )
    db.session.add(execution)
    db.session.commit()
    return execution


def execute_execution(execution_id: uuid.UUID) -> Execution:
    execution = db.session.get(Execution, execution_id)
    if execution is None or execution.status != "pending":
        return execution
    started = time.monotonic()

    try:
        ordered = _plan(execution.pipeline_id)
    except ServiceError as e:
        _finish(execution, "failed", str(e))
        return execution

    execution.status = "running"
    execution.started_at = _utcnow()
    db.session.commit()
    _emit(execution.id, "execution_started", {"execution": execution.to_dict()})

    failed_node: Node | None = None
    for node in ordered:
        if failed_node:
            _record_skipped(execution, node)
        elif not _run_node(execution, node):
            failed_node = node
    execution.total_duration_ms = int((time.monotonic() - started) * 1000)
    if failed_node:
        _finish(execution, "failed", f"node '{failed_node.label}' failed")
    else:
        _finish(execution, "success")
    return execution

def get_owned_execution(user_id: uuid.UUID, execution_id: uuid.UUID) -> Execution:
    execution = db.session.scalar(
        db.select(Execution)
        .join(Pipeline, Execution.pipeline_id == Pipeline.id)
        .where(
            Execution.id == execution_id,
            Pipeline.owner_id == user_id,
            Pipeline.is_active.is_(True),
        )
    )
    if execution is None:
        raise NotFoundError("execution not found")
    return execution


def list_executions(user_id: uuid.UUID, pipeline_id: uuid.UUID, limit: int = 50) -> list[Execution]:
    pipeline = get_owned_pipeline(user_id, pipeline_id)
    return list(
        db.session.scalars(
            db.select(Execution)
            .where(Execution.pipeline_id == pipeline.id)
            .order_by(Execution.created_at.desc())
            .limit(limit)
        ).all()
    )


def get_execution_detail(user_id: uuid.UUID, execution_id: uuid.UUID) -> dict:
    execution = get_owned_execution(user_id, execution_id)
    node_execs = db.session.scalars(
        db.select(NodeExecution)
        .where(NodeExecution.execution_id == execution.id)
        .order_by(NodeExecution.started_at)
    ).all()
    return {**execution.to_dict(), "node_executions": [n.to_dict() for n in node_execs]}


def list_logs(
    user_id: uuid.UUID, execution_id: uuid.UUID, after_id: int = 0, limit: int = 500
) -> list[ExecutionLog]:
    execution = get_owned_execution(user_id, execution_id)
    return list(
        db.session.scalars(
            db.select(ExecutionLog)
            .where(ExecutionLog.execution_id == execution.id, ExecutionLog.id > after_id)
            .order_by(ExecutionLog.id)
            .limit(limit)
        ).all()
    )