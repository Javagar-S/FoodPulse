from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, request

from app.extensions import db
from app.models import Ingredient, Inventory
from app.services.auth_service import role_required


ingredients_bp = Blueprint(
    "ingredients",
    __name__,
    url_prefix="/ingredients"
)


@ingredients_bp.route("", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_ingredients():

    statement = (
        db.select(Ingredient, Inventory)
        .outerjoin(
            Inventory,
            Ingredient.id == Inventory.ingredient_id
        )
        .order_by(Ingredient.name)
    )

    rows = db.session.execute(statement).all()

    data = []

    for ingredient, inventory in rows:

        data.append({
            "id": ingredient.id,
            "name": ingredient.name,
            "unit": ingredient.unit,
            "cost_per_unit": float(
                ingredient.cost_per_unit
            ),
            "current_stock": (
                float(inventory.current_stock)
                if inventory else 0
            ),
            "reorder_level": (
                float(inventory.reorder_level)
                if inventory else 0
            ),
            "is_active": ingredient.is_active
        })

    return jsonify({
        "status": "success",
        "count": len(data),
        "data": data
    })


@ingredients_bp.route(
    "/<int:ingredient_id>/cost",
    methods=["PATCH"]
)
@role_required("OWNER", "MANAGER")
def update_ingredient_cost(ingredient_id):

    ingredient = db.session.get(
        Ingredient,
        ingredient_id
    )

    if ingredient is None:
        return jsonify({
            "status": "error",
            "message": "Ingredient not found"
        }), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "status": "error",
            "message": "Valid JSON body required"
        }), 400

    try:

        cost = Decimal(str(data["cost_per_unit"]))

        if not cost.is_finite():
            raise ValueError()

        if cost < 0 or cost >= Decimal("100000000"):
            raise ValueError()

        cost = cost.quantize(Decimal("0.0001"))

    except (
        KeyError,
        TypeError,
        ValueError,
        InvalidOperation
    ):
        return jsonify({
            "status": "error",
            "message": "Invalid ingredient cost"
        }), 400

    ingredient.cost_per_unit = cost

    db.session.commit()

    return jsonify({
        "status": "success",
        "message": "Ingredient cost updated",
        "data": {
            "id": ingredient.id,
            "name": ingredient.name,
            "cost_per_unit": float(cost)
        }
    })

