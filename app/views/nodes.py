from flask import Blueprint, jsonify, request

bp = Blueprint('nodes', __name__, url_prefix='/nodes')

@bp.get('/')
def list_nodes():
    return jsonify([])

@bp.post('/')
def create_node():
    data = request.get_json()
    return jsonify(data), 201