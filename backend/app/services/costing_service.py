from decimal import Decimal

from app.extensions import db
from app.models import RecipeItem, Ingredient


def calculate_food_cost(menu_item_id):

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

    if not rows:
        return None

    total_cost = Decimal("0")

    for recipe, ingredient in rows:

        total_cost += (
            recipe.quantity * ingredient.cost_per_unit
        )

    return total_cost.quantize(Decimal("0.0001"))


def calculate_food_margin(selling_price, food_cost):

    if food_cost is None:
        return None

    return selling_price - food_cost


def calculate_food_cost_percentage(
    selling_price,
    food_cost
):

    if selling_price <= 0 or food_cost is None:
        return None

    return round(
        (food_cost / selling_price) * 100,
        2
    )
