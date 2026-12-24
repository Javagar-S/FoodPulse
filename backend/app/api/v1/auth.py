from flask import Blueprint, request, jsonify

from app.services.auth_service import (
    authenticate_user,
    generate_token,
    get_current_user,
    role_required
)


auth_bp = Blueprint(
    "auth",
    __name__,
    url_prefix="/auth"
)


@auth_bp.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Valid JSON body is required"
        }), 400

    email = data.get("email")
    password = data.get("password")

    if (
        not isinstance(email, str)
        or not isinstance(password, str)
        or not email.strip()
        or not password
    ):
        return jsonify({
            "status": "error",
            "message": "Email and password are required"
        }), 400

    user = authenticate_user(email, password)

    if user is None:
        return jsonify({
            "status": "error",
            "message": "Invalid email or password"
        }), 401

    token = generate_token(user)

    return jsonify({
        "status": "success",
        "message": "Login successful",
        "access_token": token,
        "user": user.to_dict()
    }), 200


@auth_bp.route("/me", methods=["GET"])
@role_required("OWNER", "MANAGER")
def me():

    user = get_current_user()

    return jsonify({
        "status": "success",
        "user": user.to_dict()
    }), 200


@auth_bp.route("/owner-check", methods=["GET"])
@role_required("OWNER")
def owner_check():

    return jsonify({
        "status": "success",
        "message": "Owner access verified"
    }), 200
