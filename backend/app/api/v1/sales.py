from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo

from flask import Blueprint, jsonify, request

from sqlalchemy import func
from sqlalchemy.orm import selectinload, joinedload

from app.extensions import db

from app.models import (
    SalesChannel,
    Order,
    OrderItem
)

from app.services.auth_service import (
    role_required,
    get_current_user
)

from app.services.order_service import (
    create_order,
    serialize_order,
    OrderError
)


sales_bp = Blueprint(
    "sales",
    __name__,
    url_prefix="/sales"
)

# Fixed IST offset is sufficient for this single-restaurant MVP.
from datetime import timezone

RESTAURANT_TZ = timezone(timedelta(hours=5, minutes=30))


# ==============================
# 1. SALES CHANNELS
# ==============================

@sales_bp.route("/channels", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_sales_channels():

    channels = db.session.execute(
        db.select(SalesChannel)
        .order_by(SalesChannel.name)
    ).scalars().all()

    return jsonify({
        "status": "success",
        "count": len(channels),
        "data": [
            {
                "id": channel.id,
                "name": channel.name,
                "code": channel.code,
                "commission_rate": float(
                    channel.commission_rate
                ),
                "is_active": channel.is_active
            }
            for channel in channels
        ]
    })


# ==============================
# 2. CREATE ORDER
# ==============================

@sales_bp.route("/orders", methods=["POST"])
@role_required("OWNER", "MANAGER")
def record_order():

    user = get_current_user()

    data = request.get_json(silent=True)

    try:

        result = create_order(
            restaurant_id=user.restaurant_id,
            data=data
        )

        return jsonify({
            "status": "success",
            "message": "Order recorded successfully",
            "data": result
        }), 201

    except OrderError as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400


# ==============================
# 3. ORDER HISTORY
# ==============================

@sales_bp.route("/orders", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_orders():

    user = get_current_user()

    page = request.args.get(
        "page", default=1, type=int
    )

    limit = request.args.get(
        "limit", default=20, type=int
    )

    page = max(1, page)
    limit = max(1, min(limit, 100))

    channel_code = request.args.get("channel")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")

    statement = db.select(Order).where(
        Order.restaurant_id == user.restaurant_id,
        Order.status == "COMPLETED"
    )

    if channel_code:

        statement = statement.join(
            SalesChannel
        ).where(
            SalesChannel.code == channel_code.upper()
        )

    try:

        start = None
        end = None

        if start_date:

            start = datetime.combine(
                datetime.strptime(
                    start_date, "%Y-%m-%d"
                ).date(),
                time.min,
                tzinfo=RESTAURANT_TZ
            )

            statement = statement.where(
                Order.order_date >= start
            )

        if end_date:

            end = datetime.combine(
                datetime.strptime(
                    end_date, "%Y-%m-%d"
                ).date() + timedelta(days=1),
                time.min,
                tzinfo=RESTAURANT_TZ
            )

            statement = statement.where(
                Order.order_date < end
            )

        if start and end and start >= end:
            raise ValueError()

    except (ValueError, OverflowError):

        return jsonify({
            "status": "error",
            "message": "Invalid date range. Use YYYY-MM-DD"
        }), 400

    total = db.session.scalar(
        db.select(func.count())
        .select_from(statement.subquery())
    )

    orders = db.session.execute(
        statement.options(
            selectinload(Order.items),
            joinedload(Order.channel)
        )
        .order_by(
            Order.order_date.desc(),
            Order.id.desc()
        )
        .offset((page - 1) * limit)
        .limit(limit)
    ).scalars().all()

    return jsonify({
        "status": "success",
        "pagination": {
            "page": page,
            "limit": limit,
            "total_orders": total,
            "total_pages": (
                (total + limit - 1) // limit
            )
        },
        "data": [
            serialize_order(order)
            for order in orders
        ]
    })


# ==============================
# 4. INDIVIDUAL ORDER DETAILS
# ==============================

@sales_bp.route(
    "/orders/<int:order_id>",
    methods=["GET"]
)
@role_required("OWNER", "MANAGER")
def get_order(order_id):

    user = get_current_user()

    order = db.session.execute(
        db.select(Order)
        .where(
            Order.id == order_id,
            Order.restaurant_id == user.restaurant_id,
            Order.status == "COMPLETED"
        )
        .options(
            joinedload(Order.channel),
            selectinload(Order.items)
            .joinedload(OrderItem.menu_item)
        )
    ).scalar_one_or_none()

    if order is None:

        return jsonify({
            "status": "error",
            "message": "Order not found"
        }), 404

    return jsonify({
        "status": "success",
        "data": serialize_order(
            order,
            include_items=True
        )
    })
