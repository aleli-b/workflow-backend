import re
import uuid
from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import User
from app.services.errors import (
    ConflictError,
    UnauthorizedError,
    ValidationError,
)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def register_user(email: str, username: str, password: str) -> User:
    email = email.strip().lower()
    username = username.strip()

    if not EMAIL_RE.match(email):
        raise ValidationError("invalid email")
    if not 3 <= len(username) <= 30:
        raise ValidationError("username must be 3-30 characters")
    if len(password) < 8 or len(password.encode()) > 72:
        raise ValidationError("password must be 8-72 bytes")

    taken = db.session.scalar(
        db.select(User.id).where(or_(User.email == email, User.username == username))
    )
    if taken:
        raise ConflictError("email or username already in use")

    user = User(email=email, username=username)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:  # two requests raced past the check above
        db.session.rollback()
        raise ConflictError("email or username already in use")
    return user


def authenticate(email: str, password: str) -> User:
    user = db.session.scalar(
        db.select(User).where(User.email == email.strip().lower())
    )
    if (
        user is None
        or not user.is_active
        or len(password.encode()) > 72
        or not user.check_password(password)
    ):
        # same message for every failure so attackers can't tell which emails exist
        raise UnauthorizedError("invalid credentials")

    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    return user


def issue_tokens(user: User) -> dict:
    identity = str(user.id)  # JWT subject must be a string
    return {
        "access_token": create_access_token(identity=identity),
        "refresh_token": create_refresh_token(identity=identity),
    }


def get_active_user(user_id: str) -> User:
    user = db.session.get(User, uuid.UUID(user_id))
    if user is None or not user.is_active:
        raise UnauthorizedError("unauthorized")
    return user