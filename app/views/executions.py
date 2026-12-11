from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import executions as execution_service
from app.utils.auth import current_user_id
from app.tasks import run_execution

bp = Blueprint("executions", __name__)

@bp.post("/pipelines/<uuid:pipeline_id>/executions")
@jwt_required()
def run_pipeline(pipeline_id):
    execution = execution_service.create_execution(current_user_id(), pipeline_id)
    run_execution.delay(str(execution.id))
    return jsonify(execution.to_dict()), 202


@bp.get("/pipelines/<uuid:pipeline_id>/executions")
@jwt_required()
def list_executions(pipeline_id):
    items = execution_service.list_executions(current_user_id(), pipeline_id)
    return jsonify([e.to_dict() for e in items])


@bp.get("/executions/<uuid:execution_id>")
@jwt_required()
def get_execution(execution_id):
    return jsonify(execution_service.get_execution_detail(current_user_id(), execution_id))


@bp.get("/executions/<uuid:execution_id>/logs")
@jwt_required()
def list_logs(execution_id):
    after = max(request.args.get("after", 0, type=int), 0)
    logs = execution_service.list_logs(current_user_id(), execution_id, after_id=after)
    return jsonify([log.to_dict() for log in logs])

@bp.post("/executions/<uuid:execution_id>/cancel")
@jwt_required()
def cancel_execution(execution_id):
    execution = execution_service.cancel_execution(current_user_id(), execution_id)
    return jsonify(execution.to_dict()), 202