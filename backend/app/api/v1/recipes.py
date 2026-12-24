from flask import Blueprint, jsonify

from app.extensions import db

from app.models import (
    MenuItem,
    RecipeItem,
    Ingredient
)

from app.services.auth_service import (
    role_required,
    get_current_user
)

from app.services.costing_service import (
    calculate_food_cost,
    calculate_food_cost_percentage
)


recipes_bp = Blueprint(
    "recipes",
    __name__,
    url_prefix="/recipes"
)


@recipes_bp.route("/<int:menu_item_id>", methods=["GET"])
@role_required("OWNER", "MANAGER")
def get_recipe(menu_item_id):

    user = get_current_user()

    item = db.session.get(MenuItem, menu_item_id)

    if (
        item is None
        or item.restaurant_id != user.restaurant_id
    ):
        return jsonify({
            "status": "error",
            "message": "Menu item not found"
        }), 404

    statement = (
        db.select(RecipeItem, Ingredient)
        .join(
            Ingredient,
            RecipeItem.ingredient_id == Ingredient.id
        )
        .where(
            RecipeItem.menu_item_id == menu_item_id
        )
    )

    rows = db.session.execute(statement).all()

    ingredients = []

    for recipe, ingredient in rows:

        cost = (
            recipe.quantity * ingredient.cost_per_unit
        )

        ingredients.append({
            "ingredient_id": ingredient.id,
            "ingredient_name": ingredient.name,
            "quantity": float(recipe.quantity),
            "unit": ingredient.unit,
            "unit_cost": float(
                ingredient.cost_per_unit
            ),
            "ingredient_cost": float(cost)
        })

    total_cost = calculate_food_cost(item.id)

    percentage = calculate_food_cost_percentage(
        item.selling_price,
        total_cost
    )

    return jsonify({
        "status": "success",
        "data": {
            "menu_item_id": item.id,
            "menu_item": item.name,
            "selling_price": float(
                item.selling_price
            ),
            "total_food_cost": (
                float(total_cost)
                if total_cost is not None else None
            ),
            "food_cost_percentage": (
                float(percentage)
                if percentage is not None else None
            ),
            "ingredients": ingredients
        }
    })

