from flask import Blueprint, jsonify, request

from app.services.auth_service import (
    role_required,
    get_current_user
)

from app.services.analytics_service import (
    get_dashboard_summary,
    get_daily_trends,
    get_channel_performance,
    get_dish_performance,
    get_business_insights
)


dashboard_bp = Blueprint(
    "dashboard",
    __name__,
    url_prefix="/dashboard"
)


def get_days():

    days = request.args.get(
        "days",
        default=30,
        type=int
    )

    return max(1, min(days, 365))


@dashboard_bp.route("/summary", methods=["GET"])
@role_required("OWNER", "MANAGER")
def summary():

    user = get_current_user()

    data = get_dashboard_summary(
        user.restaurant_id,
        get_days()
    )

    return jsonify({
        "status": "success",
        "data": data
    })


@dashboard_bp.route("/trends", methods=["GET"])
@role_required("OWNER", "MANAGER")
def trends():

    user = get_current_user()

    days = get_days()

    data = get_daily_trends(
        user.restaurant_id,
        days
    )

    return jsonify({
        "status": "success",
        "period_days": days,
        "data": data
    })


@dashboard_bp.route("/channels", methods=["GET"])
@role_required("OWNER", "MANAGER")
def channels():

    user = get_current_user()

    days = get_days()

    data = get_channel_performance(
        user.restaurant_id,
        days
    )

    return jsonify({
        "status": "success",
        "period_days": days,
        "data": data
    })


@dashboard_bp.route("/dishes", methods=["GET"])
@role_required("OWNER", "MANAGER")
def dishes():

    user = get_current_user()

    days = get_days()

    data = get_dish_performance(
        user.restaurant_id,
        days
    )

    sort_by = request.args.get(
        "sort_by",
        "profit"
    )

    sort_fields = {
        "profit": "contribution_profit",
        "quantity": "quantity_sold",
        "revenue": "net_sales",
        "margin": "contribution_margin"
    }

    if sort_by not in sort_fields:

        return jsonify({
            "status": "error",
            "message": "Invalid sort option"
        }), 400

    field = sort_fields[sort_by]

    data.sort(
        key=lambda item: (
            item[field] is not None,
            item[field] if item[field] is not None else 0
        ),
        reverse=True
    )

    return jsonify({
        "status": "success",
        "period_days": days,
        "count": len(data),
        "data": data
    })


@dashboard_bp.route("/insights", methods=["GET"])
@role_required("OWNER", "MANAGER")
def insights():

    user = get_current_user()

    days = get_days()

    data = get_business_insights(
        user.restaurant_id,
        days
    )

    return jsonify({
        "status": "success",
        "period_days": days,
        "count": len(data),
        "data": data
    })

