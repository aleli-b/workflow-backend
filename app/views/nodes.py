from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import nodes as node_service
from app.utils.auth import current_user_id

bp = Blueprint("nodes", __name__)


@bp.get("/pipelines/<uuid:pipeline_id>/nodes")
@jwt_required()
def list_nodes(pipeline_id):
    nodes = node_service.list_nodes(current_user_id(), pipeline_id)
    return jsonify([n.to_dict() for n in nodes])


@bp.post("/pipelines/<uuid:pipeline_id>/nodes")
@jwt_required()
def create_node(pipeline_id):
    node = node_service.create_node(
        current_user_id(), pipeline_id, request.get_json(silent=True)
    )
    return jsonify(node.to_dict()), 201


@bp.patch("/nodes/<uuid:node_id>")
@jwt_required()
def update_node(node_id):
    node = node_service.update_node(
        current_user_id(), node_id, request.get_json(silent=True)
    )
    return jsonify(node.to_dict())


@bp.delete("/nodes/<uuid:node_id>")
@jwt_required()
def delete_node(node_id):
    node_service.delete_node(current_user_id(), node_id)
    return "", 204