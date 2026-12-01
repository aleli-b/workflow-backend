import re
import uuid
from datetime import datetime, timezone

from flask_jwt_extended import create_access_token, create_refresh_token
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import User

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ValidationError(Exception):
    pass


class UserExistsError(Exception):
    pass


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
        raise UserExistsError("email or username already in use")

    user = User(email=email, username=username)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise UserExistsError("email or username already in use")
    return user


def authenticate(email: str, password: str) -> User | None:
    user = db.session.scalar(
        db.select(User).where(User.email == email.strip().lower())
    )
    if (
        user is None
        or not user.is_active
        or len(password.encode()) > 72
        or not user.check_password(password)
    ):
        return None

    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    return user


def issue_tokens(user: User) -> dict:
    identity = str(user.id)  # JWT subject must be a string
    return {
        "access_token": create_access_token(identity=identity),
        "refresh_token": create_refresh_token(identity=identity),
    }


def get_user(user_id: str) -> User | None:
    return db.session.get(User, uuid.UUID(user_id))