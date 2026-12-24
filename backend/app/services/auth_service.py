from functools import wraps

from flask import jsonify
from flask_jwt_extended import (
    jwt_required,
    get_jwt_identity,
    create_access_token
)

from app.extensions import db
from app.models.user import User


def authenticate_user(email, password):

    email = email.strip().lower()

    user = db.session.execute(
        db.select(User).where(User.email == email)
    ).scalar_one_or_none()

    if user is None:
        return None

    if not user.is_active:
        return None

    if not user.check_password(password):
        return None

    return user


def generate_token(user):

    return create_access_token(
        identity=str(user.id)
    )


def get_current_user():

    user_id = get_jwt_identity()

    try:
        return db.session.get(User, int(user_id))

    except (ValueError, TypeError):
        return None


def role_required(*allowed_roles):

    def decorator(function):

        @wraps(function)
        @jwt_required()
        def wrapper(*args, **kwargs):

            user = get_current_user()

            if user is None or not user.is_active:
                return jsonify({
                    "status": "error",
                    "message": "Invalid or inactive user"
                }), 401

            if user.role not in allowed_roles:
                return jsonify({
                    "status": "error",
                    "message": "Permission denied"
                }), 403

            return function(*args, **kwargs)

        return wrapper

    return decorator
