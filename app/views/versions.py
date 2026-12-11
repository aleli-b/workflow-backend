from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required

from app.services import versions as version_service
from app.utils.auth import current_user_id

bp = Blueprint("versions", __name__, url_prefix="/pipelines/<uuid:pipeline_id>/versions")


@bp.get("")
@jwt_required()
def list_versions(pipeline_id):
    versions = version_service.list_versions(current_user_id(), pipeline_id)
    return jsonify([v.to_dict() for v in versions])


@bp.get("/<int:version>")
@jwt_required()
def get_version(pipeline_id, version):
    v = version_service.get_version(current_user_id(), pipeline_id, version)
    return jsonify({**v.to_dict(), "snapshot": v.snapshot})


@bp.get("/diff")
@jwt_required()
def diff_versions(pipeline_id):
    diff = version_service.diff_versions(
        current_user_id(),
        pipeline_id,
        request.args.get("from", type=int),
        request.args.get("to", type=int),
    )
    return jsonify(diff)


@bp.post("/<int:version>/rollback")
@jwt_required()
def rollback(pipeline_id, version):
    v = version_service.rollback(current_user_id(), pipeline_id, version)
    return jsonify({**v.to_dict(), "snapshot": v.snapshot})