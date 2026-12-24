from flask import Blueprint, jsonify

health_bp = Blueprint("health", __name__)

@health_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "success",
        "message": "FoodPulse API is running",
        "version": "1.0"
    }), 200
