from flask import Blueprint, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt_identity, jwt_required

from app.services import auth as auth_service

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    try:
        user = auth_service.register_user(
            data.get("email") or "",
            data.get("username") or "",
            data.get("password") or "",
        )
    except auth_service.ValidationError as e:
        return jsonify(error=str(e)), 400
    except auth_service.UserExistsError as e:
        return jsonify(error=str(e)), 409
    return jsonify(user=user.to_dict(), **auth_service.issue_tokens(user)), 201


@bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    user = auth_service.authenticate(
        data.get("email") or "", data.get("password") or ""
    )
    if user is None:
        return jsonify(error="invalid credentials"), 401
    return jsonify(user=user.to_dict(), **auth_service.issue_tokens(user))


@bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = auth_service.get_user(get_jwt_identity())
    if user is None or not user.is_active:
        return jsonify(error="unauthorized"), 401
    return jsonify(access_token=create_access_token(identity=str(user.id)))


@bp.get("/me")
@jwt_required()
def me():
    user = auth_service.get_user(get_jwt_identity())
    if user is None or not user.is_active:
        return jsonify(error="unauthorized"), 401
    return jsonify(user.to_dict())