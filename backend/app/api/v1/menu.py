from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import MenuItem, Category

from app.services.auth_service import (
    role_required,
    get_current_user
)

from app.services.costing_service import (
    calculate_food_cost,
    calculate_food_margin,
    calculate_food_cost_percentage
)


menu_bp = Blueprint(
    "menu",
    __name__,
    url_prefix="/menu"
)


def serialize_menu_item(item):

    food_cost = calculate_food_cost(item.id)

    margin = calculate_food_margin(
        item.selling_price,
        food_cost
    )

    percentage = calculate_food_cost_percentage(
        item.selling_price,
        food_cost
    )

    return {
        "id": item.id,
        "name": item.name,
        "sku": item.sku,
        "category": item.category.name,
        "category_id": item.category_id,
        "description": item.description,
        "selling_price": float(item.selling_price),
        "food_cost": (
            float(food_cost)
            if food_cost is not None else None
        ),
        "food_margin": (
            float(margin)
            if margin is not None else None
        ),
        "food_cost_percentage": (
            float(percentage)
            if percentage is not None else None
        ),
        "is_active": item.is_active
    }


@menu_bp.route("/categories", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_categories():

    categories = db.session.execute(
        db.select(Category).order_by(Category.name)
    ).scalars().all()

    return jsonify({
        "status": "success",
        "data": [
            {
                "id": category.id,
                "name": category.name,
                "description": category.description,
                "is_active": category.is_active
            }
            for category in categories
        ]
    })


@menu_bp.route("/items", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_menu_items():

    user = get_current_user()

    statement = db.select(MenuItem).where(
        MenuItem.restaurant_id == user.restaurant_id
    )

    items = db.session.execute(
        statement.order_by(MenuItem.name)
    ).scalars().all()

    return jsonify({
        "status": "success",
        "count": len(items),
        "data": [
            serialize_menu_item(item)
            for item in items
        ]
    })


@menu_bp.route("/items/<int:item_id>", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_menu_item(item_id):

    user = get_current_user()

    item = db.session.get(MenuItem, item_id)

    if (
        item is None
        or item.restaurant_id != user.restaurant_id
    ):
        return jsonify({
            "status": "error",
            "message": "Menu item not found"
        }), 404

    return jsonify({
        "status": "success",
        "data": serialize_menu_item(item)
    })


@menu_bp.route("/items", methods=["POST"])
@role_required("OWNER", "MANAGER")
def create_menu_item():

    user = get_current_user()
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Valid JSON body required"
        }), 400

    try:

        name = data["name"].strip()
        sku = data["sku"].strip().upper()
        category_id = int(data["category_id"])
        price = Decimal(str(data["selling_price"]))

        if not name or len(name) > 150:
            raise ValueError()

        if not sku or len(sku) > 50:
            raise ValueError()

        if not price.is_finite():
            raise ValueError()

        if price < 0 or price >= Decimal("10000000000"):
            raise ValueError()

        price = price.quantize(Decimal("0.01"))

        description = data.get("description")

        if description is not None and not isinstance(
            description, str
        ):
            raise ValueError()

    except (
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        InvalidOperation
    ):
        return jsonify({
            "status": "error",
            "message": "Invalid menu item data"
        }), 400

    category = db.session.get(Category, category_id)

    if category is None or not category.is_active:
        return jsonify({
            "status": "error",
            "message": "Invalid category"
        }), 400

    item = MenuItem(
        restaurant_id=user.restaurant_id,
        category_id=category_id,
        name=name,
        sku=sku,
        description=description,
        selling_price=price
    )

    try:

        db.session.add(item)
        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        return jsonify({
            "status": "error",
            "message": "Duplicate SKU or invalid data"
        }), 409

    return jsonify({
        "status": "success",
        "message": "Menu item created",
        "data": serialize_menu_item(item)
    }), 201


@menu_bp.route(
    "/items/<int:item_id>/price",
    methods=["PATCH"]
)
@role_required("OWNER", "MANAGER")
def update_menu_price(item_id):

    user = get_current_user()

    item = db.session.get(MenuItem, item_id)

    if (
        item is None
        or item.restaurant_id != user.restaurant_id
    ):
        return jsonify({
            "status": "error",
            "message": "Menu item not found"
        }), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Valid JSON body required"
        }), 400

    try:

        price = Decimal(str(data["selling_price"]))

        if not price.is_finite():
            raise ValueError()

        if price < 0 or price >= Decimal("10000000000"):
            raise ValueError()

        item.selling_price = price.quantize(
            Decimal("0.01")
        )

    except (
        KeyError,
        ValueError,
        TypeError,
        InvalidOperation
    ):
        return jsonify({
            "status": "error",
            "message": "Invalid selling price"
        }), 400

    db.session.commit()

    return jsonify({
        "status": "success",
        "message": "Selling price updated",
        "data": serialize_menu_item(item)
    })

