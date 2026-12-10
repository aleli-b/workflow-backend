import uuid

from flask import session
from flask_jwt_extended import decode_token
from flask_socketio import ConnectionRefusedError, join_room

from app.extensions import socketio
from app.services.auth import get_active_user
from app.services.errors import ServiceError
from app.services.executions import execution_room, get_owned_execution


@socketio.on("connect")
def on_connect(auth):
    try:
        claims = decode_token((auth or {}).get("token", ""))
        if claims.get("type") != "access":
            raise ValueError("not an access token")
        user = get_active_user(claims["sub"])
    except Exception:
        raise ConnectionRefusedError("unauthorized")
    session["user_id"] = str(user.id)


@socketio.on("subscribe")
def on_subscribe(data):
    try:
        execution_id = uuid.UUID(str((data or {}).get("execution_id")))
        get_owned_execution(uuid.UUID(session["user_id"]), execution_id)
    except (ValueError, KeyError, ServiceError):
        return {"ok": False}
    join_room(execution_room(execution_id))
    return {"ok": True}