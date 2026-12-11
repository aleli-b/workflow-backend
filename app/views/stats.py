from flask import Blueprint, jsonify
from flask_jwt_extended import jwt_required

from app.services import stats as stats_service
from app.utils.auth import current_user_id

bp = Blueprint("stats", __name__)


@bp.get("/stats")
@jwt_required()
def list_stats():
    return jsonify(stats_service.list_stats(current_user_id()))


@bp.get("/pipelines/<uuid:pipeline_id>/stats")
@jwt_required()
def get_stats(pipeline_id):
    return jsonify(stats_service.get_stats(current_user_id(), pipeline_id))