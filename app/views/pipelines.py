from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import pipelines as pipeline_service
from app.utils.auth import current_user_id

bp = Blueprint("pipelines", __name__, url_prefix="/pipelines")


@bp.get("")
@jwt_required()
def list_pipelines():
    items = pipeline_service.list_pipelines(current_user_id())
    return jsonify([p.to_dict() for p in items])


@bp.post("")
@jwt_required()
def create_pipeline():
    data = request.get_json(silent=True) or {}
    pipeline = pipeline_service.create_pipeline(current_user_id(), data.get("name"))
    return jsonify(pipeline.to_dict()), 201