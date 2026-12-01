from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from app.services import auth as auth_service

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    user = auth_service.register_user(
        data.get("email") or "",
        data.get("username") or "",
        data.get("password") or "",
    )
    return jsonify(user=user.to_dict(), **auth_service.issue_tokens(user)), 201


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    user = auth_service.authenticate(
        data.get("email") or "", data.get("password") or ""
    )
    return jsonify(user=user.to_dict(), **auth_service.issue_tokens(user))


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = auth_service.get_active_user(get_jwt_identity())
    return jsonify(access_token=create_access_token(identity=str(user.id)))


@bp.get("/me")
@jwt_required()
def me():
    user = auth_service.get_active_user(get_jwt_identity())
    return jsonify(user.to_dict())