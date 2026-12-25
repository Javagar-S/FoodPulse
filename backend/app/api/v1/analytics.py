
from flask import (
    Blueprint,
    jsonify,
    request,
    current_app
)

from flask_jwt_extended import jwt_required
from sqlalchemy.exc import SQLAlchemyError

from app.services.auth_service import get_current_user
from app.services import warehouse_analytics_service as service
from app.services import analytics_service as service
from app.services import warehouse_analytics_service as service


analytics_bp = Blueprint(
    "analytics",
    __name__,
    url_prefix="/analytics"
)


def get_days():

    days = request.args.get(
        "days",
        default="30"
    )

    try:
        days = int(days)
    except (ValueError, TypeError):
        raise ValueError(
            "days must be an integer"
        )

    if not 1 <= days <= 365:
        raise ValueError(
            "days must be between 1 and 365"
        )

    return days


@analytics_bp.errorhandler(ValueError)
def handle_invalid_input(error):

    return jsonify({
        "error": str(error)
    }), 400


@analytics_bp.errorhandler(SQLAlchemyError)
def handle_database_error(error):

    current_app.logger.exception(
        "Warehouse query failed"
    )

    return jsonify({
        "error": "Analytics temporarily unavailable"
    }), 503


@analytics_bp.before_request
@jwt_required()
def authorize():

    user = get_current_user()

    if not user or not user.is_active:

        return jsonify({
            "error": "Unauthorized"
        }), 401

    if user.role not in {"OWNER", "MANAGER"}:

        return jsonify({
            "error": "Forbidden"
        }), 403


@analytics_bp.get("/summary")
def summary():

    user = get_current_user()

    freshness = service.get_freshness()

    if not freshness:
        return jsonify({
            "error": "No successful warehouse snapshot"
        }), 503

    return jsonify(
        service.get_summary(
            user.restaurant_id,
            get_days()
        )
    )


@analytics_bp.get("/trends")
def trends():

    user = get_current_user()

    return jsonify(
        service.get_trends(
            user.restaurant_id,
            get_days()
        )
    )


@analytics_bp.get("/channels")
def channels():

    user = get_current_user()

    return jsonify(
        service.get_channels(
            user.restaurant_id,
            get_days()
        )
    )


@analytics_bp.get("/dishes")
def dishes():

    user = get_current_user()

    return jsonify(
        service.get_dishes(
            user.restaurant_id,
            get_days()
        )
    )


@analytics_bp.get("/categories")
def categories():

    user = get_current_user()

    return jsonify(
        service.get_categories(
            user.restaurant_id,
            get_days()
        )
    )


@analytics_bp.get("/inventory")
def inventory():

    return jsonify(
        service.get_inventory()
    )


@analytics_bp.get("/wastage")
def wastage():

    return jsonify(
        service.get_wastage(get_days())
    )


@analytics_bp.get("/pipeline")
def pipeline():

    user = get_current_user()

    if user.role != "OWNER":

        return jsonify({
            "error": "Owner access required"
        }), 403

    return jsonify(
        service.get_pipeline_history()
    )


@analytics_bp.get("/freshness")
def freshness():

    return jsonify(
        service.get_freshness()
    )

