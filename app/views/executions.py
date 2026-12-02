from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import executions as execution_service
from app.utils.auth import current_user_id

bp = Blueprint("executions", __name__)  # no url_prefix: each route has its full path


@bp.post("/pipelines/<uuid:pipeline_id>/executions")
@jwt_required()
def run_pipeline(pipeline_id):
    execution = execution_service.create_execution(current_user_id(), pipeline_id)
    execution_service.start_execution(
        current_app._get_current_object(), execution.id
    )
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