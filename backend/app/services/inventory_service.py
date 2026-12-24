from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.models import Ingredient, Inventory, StockMovement


INCOMING_MOVEMENTS = {
    "PURCHASE",
    "ADJUSTMENT_IN"
}

OUTGOING_MOVEMENTS = {
    "CONSUMPTION",
    "WASTAGE",
    "ADJUSTMENT_OUT"
}

VALID_MOVEMENTS = (
    INCOMING_MOVEMENTS | OUTGOING_MOVEMENTS
)


class InventoryError(Exception):
    pass


def validate_decimal(value, allow_zero=False):

    try:
        number = Decimal(str(value))

        if not number.is_finite():
            raise ValueError()

        if number < 0:
            raise ValueError()

        if not allow_zero and number == 0:
            raise ValueError()

        if number >= Decimal("100000000"):
            raise ValueError()

        rounded = number.quantize(Decimal("0.0001"))

        if rounded != number:
            raise ValueError()

        return rounded

    except (InvalidOperation, ValueError, TypeError):
        raise InventoryError("Invalid quantity or cost")


def record_stock_movement(
    ingredient_id,
    movement_type,
    quantity,
    unit_cost=None,
    reference=None,
    notes=None
):

    if movement_type not in VALID_MOVEMENTS:
        raise InventoryError("Invalid movement type")

    quantity = validate_decimal(quantity)

    try:

        ingredient = db.session.execute(
            db.select(Ingredient)
            .where(Ingredient.id == ingredient_id)
            .with_for_update()
        ).scalar_one_or_none()

        if ingredient is None:
            raise InventoryError("Ingredient not found")

        if not ingredient.is_active:
            raise InventoryError("Ingredient is inactive")

        inventory = db.session.execute(
            db.select(Inventory)
            .where(
                Inventory.ingredient_id == ingredient_id
            )
            .with_for_update()
        ).scalar_one_or_none()

        if inventory is None:

            inventory = Inventory(
                ingredient_id=ingredient_id,
                current_stock=Decimal("0"),
                reorder_level=Decimal("0")
            )

            db.session.add(inventory)

        previous_stock = inventory.current_stock

        if movement_type in INCOMING_MOVEMENTS:

            new_stock = previous_stock + quantity

        else:

            if quantity > previous_stock:
                raise InventoryError(
                    "Insufficient stock"
                )

            new_stock = previous_stock - quantity

        if new_stock >= Decimal("100000000"):
            raise InventoryError("Stock limit exceeded")

        if movement_type == "PURCHASE":

            if unit_cost is None:
                raise InventoryError(
                    "Purchase unit cost is required"
                )

            cost = validate_decimal(
                unit_cost,
                allow_zero=True
            )

        else:

            cost = ingredient.cost_per_unit

        inventory.current_stock = new_stock

        movement = StockMovement(
            ingredient_id=ingredient_id,
            movement_type=movement_type,
            quantity=quantity,
            unit_cost=cost,
            reference=reference,
            notes=notes
        )

        db.session.add(movement)

        db.session.commit()

        return {
            "movement_id": movement.id,
            "ingredient_id": ingredient.id,
            "ingredient_name": ingredient.name,
            "movement_type": movement_type,
            "quantity": float(quantity),
            "unit": ingredient.unit,
            "unit_cost": float(cost),
            "movement_value": float(quantity * cost),
            "previous_stock": float(previous_stock),
            "current_stock": float(new_stock),
            "is_low_stock": (
                new_stock <= inventory.reorder_level
            )
        }

    except Exception:

        db.session.rollback()
        raise

