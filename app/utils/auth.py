import uuid

from flask_jwt_extended import get_jwt_identity

def current_user_id() -> uuid.UUID:
    return uuid.UUID(get_jwt_identity())