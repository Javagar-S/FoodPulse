from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from sqlalchemy.exc import IntegrityError

from app.extensions import db

from app.models import (
    Order,
    OrderItem,
    SalesChannel,
    MenuItem,
    RecipeItem,
    Ingredient,
    Inventory,
    StockMovement
)


class OrderError(Exception):
    pass


def money(value):

    try:
        amount = Decimal(str(value))

        if not amount.is_finite():
            raise ValueError()

        if amount < 0:
            raise ValueError()

        amount = amount.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

        if amount >= Decimal("10000000000"):
            raise ValueError()

        return amount

    except (InvalidOperation, ValueError, TypeError):
        raise OrderError("Invalid monetary amount")


def serialize_order(order, include_items=False):

    food_cost = sum(
        (
            item.quantity * item.unit_food_cost
            for item in order.items
        ),
        Decimal("0")
    )

    net_sales = (
        order.gross_amount - order.discount_amount
    )

    contribution_profit = (
        net_sales
        - order.commission_amount
        - order.packaging_cost
        - food_cost
    )

    margin = (
        contribution_profit / net_sales * 100
        if net_sales > 0
        else None
    )

    data = {
        "id": order.id,
        "external_order_id": order.external_order_id,
        "channel": order.channel.name,
        "channel_code": order.channel.code,
        "order_type": order.order_type,
        "order_date": order.order_date.isoformat(),
        "status": order.status,
        "gross_amount": float(order.gross_amount),
        "discount_amount": float(order.discount_amount),
        "net_sales": float(net_sales),
        "tax_amount": float(order.tax_amount),
        "commission_amount": float(
            order.commission_amount
        ),
        "packaging_cost": float(order.packaging_cost),
        "food_cost": round(float(food_cost), 2),
        "contribution_profit": round(
            float(contribution_profit), 2
        ),
        "contribution_margin": (
            round(float(margin), 2)
            if margin is not None else None
        )
    }

    if include_items:

        data["items"] = [
            {
                "menu_item_id": item.menu_item_id,
                "menu_item": item.menu_item.name,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
                "unit_food_cost": float(
                    item.unit_food_cost
                ),
                "total_price": float(
                    item.quantity * item.unit_price
                ),
                "total_food_cost": float(
                    item.quantity * item.unit_food_cost
                )
            }
            for item in order.items
        ]

    return data


def create_order(restaurant_id, data):

    if not isinstance(data, dict):
        raise OrderError("Valid JSON body required")

    try:

        channel_code = data["channel_code"].strip().upper()

        external_order_id = (
            data["external_order_id"].strip()
        )

        order_type = data["order_type"].strip().upper()

        items = data["items"]

    except (KeyError, AttributeError, TypeError):

        raise OrderError("Required order fields are missing")

    if not external_order_id or len(external_order_id) > 100:
        raise OrderError("Invalid external order ID")

    if order_type not in {
        "DINE_IN", "TAKEAWAY", "DELIVERY"
    }:
        raise OrderError("Invalid order type")

    if not isinstance(items, list) or not 1 <= len(items) <= 100:
        raise OrderError("Order must contain 1 to 100 items")

    discount = money(data.get("discount_amount", 0))
    packaging = money(data.get("packaging_cost", 0))
    tax = money(data.get("tax_amount", 0))

    try:

        # 1. Validate sales channel

        channel = db.session.execute(
            db.select(SalesChannel).where(
                SalesChannel.code == channel_code,
                SalesChannel.is_active.is_(True)
            )
        ).scalar_one_or_none()

        if channel is None:
            raise OrderError("Invalid sales channel")

        # 2. Prevent duplicate orders

        existing_order = db.session.execute(
            db.select(Order).where(
                Order.restaurant_id == restaurant_id,
                Order.channel_id == channel.id,
                Order.external_order_id == external_order_id
            )
        ).scalar_one_or_none()

        if existing_order:
            raise OrderError("Order already exists")

        # 3. Validate menu items and load recipes

        prepared_items = []

        required_stock = defaultdict(
            lambda: Decimal("0")
        )

        gross_amount = Decimal("0")

        for line in items:

            if not isinstance(line, dict):
                raise OrderError("Invalid order item")

            menu_item_id = line.get("menu_item_id")
            quantity = line.get("quantity")

            if type(menu_item_id) is not int or menu_item_id <= 0:
                raise OrderError("Invalid menu item ID")

            if type(quantity) is not int or not 1 <= quantity <= 1000:
                raise OrderError("Invalid item quantity")

            menu_item = db.session.get(
                MenuItem,
                menu_item_id
            )

            if (
                menu_item is None
                or not menu_item.is_active
                or menu_item.restaurant_id != restaurant_id
            ):
                raise OrderError("Invalid or inactive menu item")

            recipe_items = db.session.execute(
                db.select(RecipeItem).where(
                    RecipeItem.menu_item_id == menu_item.id
                )
            ).scalars().all()

            if not recipe_items:
                raise OrderError(
                    f"Recipe missing for {menu_item.name}"
                )

            for recipe in recipe_items:

                required_stock[recipe.ingredient_id] += (
                    recipe.quantity * quantity
                )

            unit_price = menu_item.selling_price

            gross_amount += unit_price * quantity

            prepared_items.append({
                "menu_item": menu_item,
                "quantity": quantity,
                "unit_price": unit_price,
                "recipes": recipe_items
            })

        gross_amount = money(gross_amount)

        if discount > gross_amount:
            raise OrderError(
                "Discount cannot exceed gross sales"
            )

        # 4. Lock ingredients and inventory rows

        ingredient_ids = sorted(required_stock.keys())

        ingredients = db.session.execute(
            db.select(Ingredient)
            .where(Ingredient.id.in_(ingredient_ids))
            .order_by(Ingredient.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalars().all()

        ingredient_map = {
            ingredient.id: ingredient
            for ingredient in ingredients
        }

        inventory_rows = db.session.execute(
            db.select(Inventory)
            .where(
                Inventory.ingredient_id.in_(ingredient_ids)
            )
            .order_by(Inventory.ingredient_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalars().all()

        inventory_map = {
            row.ingredient_id: row
            for row in inventory_rows
        }

        # 5. Check available stock

        for ingredient_id, required in required_stock.items():

            ingredient = ingredient_map.get(ingredient_id)
            inventory = inventory_map.get(ingredient_id)

            if ingredient is None or not ingredient.is_active:
                raise OrderError("Recipe contains inactive ingredient")

            if inventory is None:
                raise OrderError(
                    f"Inventory missing for {ingredient.name}"
                )

            if inventory.current_stock < required:

                raise OrderError(
                    f"Insufficient stock for {ingredient.name}. "
                    f"Required: {required} {ingredient.unit}, "
                    f"Available: {inventory.current_stock}"
                )

        # 6. Calculate platform commission

        net_sales = gross_amount - discount

        if "commission_amount" in data:

            commission = money(data["commission_amount"])

        else:

            commission = money(
                net_sales * channel.commission_rate / 100
            )

        # 7. Create order

        order = Order(
            restaurant_id=restaurant_id,
            channel_id=channel.id,
            external_order_id=external_order_id,
            order_type=order_type,
            order_date=datetime.now(timezone.utc),
            status="COMPLETED",
            gross_amount=gross_amount,
            discount_amount=discount,
            tax_amount=tax,
            commission_amount=commission,
            packaging_cost=packaging
        )

        db.session.add(order)
        db.session.flush()

        # 8. Create order items with historical food costs

        for line in prepared_items:

            food_cost = Decimal("0")

            for recipe in line["recipes"]:

                ingredient = ingredient_map[
                    recipe.ingredient_id
                ]

                food_cost += (
                    recipe.quantity
                    * ingredient.cost_per_unit
                )

            food_cost = food_cost.quantize(
                Decimal("0.0001"),
                rounding=ROUND_HALF_UP
            )

            if food_cost >= Decimal("100000000"):
                raise OrderError("Food cost exceeds storage limit")

            order_item = OrderItem(
                order_id=order.id,
                menu_item_id=line["menu_item"].id,
                quantity=line["quantity"],
                unit_price=line["unit_price"],
                unit_food_cost=food_cost
            )

            db.session.add(order_item)

        # 9. Deduct inventory and record movements

        for ingredient_id, required in required_stock.items():

            ingredient = ingredient_map[ingredient_id]

            inventory = inventory_map[ingredient_id]

            inventory.current_stock -= required

            movement = StockMovement(
                ingredient_id=ingredient_id,
                movement_type="CONSUMPTION",
                quantity=required,
                unit_cost=ingredient.cost_per_unit,
                reference=f"ORDER-{order.id}",
                notes="Automatic consumption from sales order"
            )

            db.session.add(movement)

        # 10. Commit everything together

        db.session.flush()

        result = serialize_order(
            order,
            include_items=True
        )

        db.session.commit()

        return result

    except IntegrityError:

        db.session.rollback()

        raise OrderError(
            "Duplicate order or database constraint violation"
        )

    except Exception:

        db.session.rollback()
        raise
