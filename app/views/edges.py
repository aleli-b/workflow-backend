from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import edges as edge_service
from app.utils.auth import current_user_id

bp = Blueprint("edges", __name__)


@bp.get("/pipelines/<uuid:pipeline_id>/edges")
@jwt_required()
def list_edges(pipeline_id):
    edges = edge_service.list_edges(current_user_id(), pipeline_id)
    return jsonify([e.to_dict() for e in edges])


@bp.post("/pipelines/<uuid:pipeline_id>/edges")
@jwt_required()
def create_edge(pipeline_id):
    edge = edge_service.create_edge(
        current_user_id(), pipeline_id, request.get_json(silent=True)
    )
    return jsonify(edge.to_dict()), 201


@bp.delete("/edges/<uuid:edge_id>")
@jwt_required()
def delete_edge(edge_id):
    edge_service.delete_edge(current_user_id(), edge_id)
    return "", 204