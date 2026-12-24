from decimal import Decimal
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from app.extensions import db

from app.models import (
    Ingredient,
    Inventory,
    StockMovement
)

from app.services.auth_service import role_required

from app.services.inventory_service import (
    record_stock_movement,
    InventoryError
)


inventory_bp = Blueprint(
    "inventory",
    __name__,
    url_prefix="/inventory"
)


def serialize_inventory(ingredient, inventory):

    stock = (
        inventory.current_stock
        if inventory else Decimal("0")
    )

    reorder = (
        inventory.reorder_level
        if inventory else Decimal("0")
    )

    stock_value = stock * ingredient.cost_per_unit

    return {
        "ingredient_id": ingredient.id,
        "ingredient_name": ingredient.name,
        "unit": ingredient.unit,
        "current_stock": float(stock),
        "reorder_level": float(reorder),
        "cost_per_unit": float(
            ingredient.cost_per_unit
        ),
        "stock_value": float(stock_value),
        "is_low_stock": stock <= reorder,
        "updated_at": (
            inventory.updated_at.isoformat()
            if inventory and inventory.updated_at
            else None
        )
    }


# ==============================
# 1. INVENTORY OVERVIEW
# ==============================

@inventory_bp.route("", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_inventory():

    statement = (
        db.select(Ingredient, Inventory)
        .outerjoin(
            Inventory,
            Ingredient.id == Inventory.ingredient_id
        )
        .where(Ingredient.is_active.is_(True))
        .order_by(Ingredient.name)
    )

    rows = db.session.execute(statement).all()

    items = [
        serialize_inventory(ingredient, inventory)
        for ingredient, inventory in rows
    ]

    total_value = sum(
        (
            inventory.current_stock
            * ingredient.cost_per_unit
            for ingredient, inventory in rows
            if inventory is not None
        ),
        Decimal("0")
    )

    return jsonify({
        "status": "success",
        "summary": {
            "total_ingredients": len(items),
            "low_stock_count": sum(
                1 for item in items
                if item["is_low_stock"]
            ),
            "total_inventory_value": float(total_value)
        },
        "data": items
    })


# ==============================
# 2. LOW STOCK ALERTS
# ==============================

@inventory_bp.route("/low-stock", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_low_stock():

    statement = (
        db.select(Ingredient, Inventory)
        .outerjoin(
            Inventory,
            Ingredient.id == Inventory.ingredient_id
        )
        .where(Ingredient.is_active.is_(True))
        .where(
            func.coalesce(Inventory.current_stock, 0)
            <= func.coalesce(Inventory.reorder_level, 0)
        )
        .order_by(Ingredient.name)
    )

    rows = db.session.execute(statement).all()

    items = [
        serialize_inventory(ingredient, inventory)
        for ingredient, inventory in rows
    ]

    return jsonify({
        "status": "success",
        "count": len(items),
        "data": items
    })


# ==============================
# 3. RECORD STOCK MOVEMENT
# ==============================

@inventory_bp.route("/movements", methods=["POST"])
@role_required("OWNER", "MANAGER")
def create_stock_movement():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Valid JSON body required"
        }), 400

    ingredient_id = data.get("ingredient_id")
    movement_type = data.get("movement_type")

    if type(ingredient_id) is not int or ingredient_id <= 0:
        return jsonify({
            "status": "error",
            "message": "Invalid ingredient ID"
        }), 400

    if not isinstance(movement_type, str):
        return jsonify({
            "status": "error",
            "message": "Movement type is required"
        }), 400

    reference = data.get("reference")
    notes = data.get("notes")

    if reference is not None and (
        not isinstance(reference, str)
        or len(reference) > 100
    ):
        return jsonify({
            "status": "error",
            "message": "Invalid reference"
        }), 400

    if notes is not None and not isinstance(notes, str):
        return jsonify({
            "status": "error",
            "message": "Invalid notes"
        }), 400

    try:

        result = record_stock_movement(
            ingredient_id=ingredient_id,
            movement_type=movement_type.strip().upper(),
            quantity=data.get("quantity"),
            unit_cost=data.get("unit_cost"),
            reference=reference,
            notes=notes
        )

        return jsonify({
            "status": "success",
            "message": "Stock movement recorded",
            "data": result
        }), 201

    except InventoryError as error:

        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400


# ==============================
# 4. STOCK MOVEMENT HISTORY
# ==============================

@inventory_bp.route("/movements", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_stock_movements():

    statement = (
        db.select(StockMovement, Ingredient)
        .join(
            Ingredient,
            StockMovement.ingredient_id == Ingredient.id
        )
    )

    movement_type = request.args.get("movement_type")
    ingredient_id = request.args.get(
        "ingredient_id",
        type=int
    )

    limit = request.args.get(
        "limit",
        default=100,
        type=int
    )

    limit = max(1, min(limit, 500))

    if movement_type:

        statement = statement.where(
            StockMovement.movement_type
            == movement_type.strip().upper()
        )

    if ingredient_id is not None:

        statement = statement.where(
            StockMovement.ingredient_id == ingredient_id
        )

    statement = statement.order_by(
        StockMovement.created_at.desc(),
        StockMovement.id.desc()
    ).limit(limit)

    rows = db.session.execute(statement).all()

    data = []

    for movement, ingredient in rows:

        data.append({
            "id": movement.id,
            "ingredient_id": ingredient.id,
            "ingredient_name": ingredient.name,
            "movement_type": movement.movement_type,
            "quantity": float(movement.quantity),
            "unit": ingredient.unit,
            "unit_cost": float(movement.unit_cost),
            "movement_value": float(
                movement.quantity * movement.unit_cost
            ),
            "reference": movement.reference,
            "notes": movement.notes,
            "created_at": movement.created_at.isoformat()
        })

    return jsonify({
        "status": "success",
        "count": len(data),
        "data": data
    })


# ==============================
# 5. WASTAGE ANALYTICS
# ==============================

@inventory_bp.route("/wastage", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_wastage():

    days = request.args.get(
        "days",
        default=30,
        type=int
    )

    days = max(1, min(days, 365))

    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=days)

    quantity = func.sum(StockMovement.quantity)

    cost = func.sum(
        StockMovement.quantity * StockMovement.unit_cost
    )

    statement = (
        db.select(
            Ingredient.id,
            Ingredient.name,
            Ingredient.unit,
            quantity.label("wasted_quantity"),
            cost.label("wastage_cost"),
            func.count(StockMovement.id).label("events")
        )
        .join(
            Ingredient,
            StockMovement.ingredient_id == Ingredient.id
        )
        .where(
            StockMovement.movement_type == "WASTAGE",
            StockMovement.created_at >= start_date,
            StockMovement.created_at <= end_date
        )
        .group_by(
            Ingredient.id,
            Ingredient.name,
            Ingredient.unit
        )
        .order_by(cost.desc())
    )

    rows = db.session.execute(statement).all()

    total_cost = sum(
        (row.wastage_cost for row in rows),
        Decimal("0")
    )

    return jsonify({
        "status": "success",
        "period_days": days,
        "summary": {
            "total_wastage_cost": float(total_cost),
            "affected_ingredients": len(rows),
            "wastage_events": sum(
                row.events for row in rows
            )
        },
        "data": [
            {
                "ingredient_id": row.id,
                "ingredient_name": row.name,
                "unit": row.unit,
                "wasted_quantity": float(
                    row.wasted_quantity
                ),
                "wastage_cost": float(row.wastage_cost),
                "events": row.events
            }
            for row in rows
        ]
    })

