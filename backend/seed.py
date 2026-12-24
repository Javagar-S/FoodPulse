import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app import create_app
from app.extensions import db

from app.models import (
    Restaurant,
    Category,
    MenuItem,
    Ingredient,
    RecipeItem,
    Inventory,
    StockMovement,
    SalesChannel,
    Order,
    OrderItem,
)

app = create_app()

random.seed(42)


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def seed_database():

    # Prevent duplicate seeding
    if Restaurant.query.first():
        print("Restaurant data already exists.")
        print("Seeding skipped to prevent duplicates.")
        return

    try:

        # ==========================
        # 1. RESTAURANT
        # ==========================

        restaurant = Restaurant(
            name="South Spice Kitchen",
            address="Bengaluru, Karnataka",
            currency="INR"
        )

        db.session.add(restaurant)
        db.session.flush()

        # ==========================
        # 2. CATEGORIES
        # ==========================

        categories = {}

        for name in [
            "Breakfast",
            "Main Course",
            "Snacks",
            "Beverages"
        ]:
            category = Category(name=name)
            db.session.add(category)
            categories[name] = category

        db.session.flush()

        # ==========================
        # 3. INGREDIENTS
        # ==========================

        ingredient_data = [
            ("Rice", "kg", 60, 100, 20),
            ("Urad Dal", "kg", 120, 50, 10),
            ("Potato", "kg", 40, 60, 10),
            ("Onion", "kg", 35, 50, 10),
            ("Cooking Oil", "litre", 150, 40, 8),
            ("Rava", "kg", 55, 30, 5),
            ("Milk", "litre", 55, 30, 5),
            ("Sugar", "kg", 45, 25, 5),
            ("Coffee Powder", "kg", 500, 10, 2),
            ("Toor Dal", "kg", 140, 40, 8),
        ]

        ingredients = {}

        for name, unit, cost, stock, reorder in ingredient_data:

            ingredient = Ingredient(
                name=name,
                unit=unit,
                cost_per_unit=Decimal(str(cost))
            )

            db.session.add(ingredient)
            db.session.flush()

            ingredients[name] = ingredient

            inventory = Inventory(
                ingredient_id=ingredient.id,
                current_stock=stock,
                reorder_level=reorder
            )

            movement = StockMovement(
                ingredient_id=ingredient.id,
                movement_type="ADJUSTMENT_IN",
                quantity=stock,
                unit_cost=Decimal(str(cost)),
                notes="Initial opening stock"
            )

            db.session.add(inventory)
            db.session.add(movement)

        # ==========================
        # 4. MENU ITEMS
        # ==========================

        menu_data = [
            ("Idli", "FP001", "Breakfast", 40),
            ("Plain Dosa", "FP002", "Breakfast", 60),
            ("Masala Dosa", "FP003", "Breakfast", 80),
            ("Upma", "FP004", "Breakfast", 50),
            ("Sambar Rice", "FP005", "Main Course", 100),
            ("Lemon Rice", "FP006", "Main Course", 90),
            ("Medu Vada", "FP007", "Snacks", 35),
            ("Filter Coffee", "FP008", "Beverages", 30),
        ]

        menu_items = {}

        for name, sku, category, price in menu_data:

            item = MenuItem(
                restaurant_id=restaurant.id,
                category_id=categories[category].id,
                name=name,
                sku=sku,
                selling_price=money(price)
            )

            db.session.add(item)
            menu_items[name] = item

        db.session.flush()

        # ==========================
        # 5. RECIPES
        # ==========================

        recipes = {
            "Idli": {
                "Rice": 0.100,
                "Urad Dal": 0.035,
            },
            "Plain Dosa": {
                "Rice": 0.120,
                "Urad Dal": 0.040,
                "Cooking Oil": 0.015,
            },
            "Masala Dosa": {
                "Rice": 0.120,
                "Urad Dal": 0.040,
                "Potato": 0.100,
                "Cooking Oil": 0.020,
            },
            "Upma": {
                "Rava": 0.150,
                "Onion": 0.030,
                "Cooking Oil": 0.015,
            },
            "Sambar Rice": {
                "Rice": 0.180,
                "Toor Dal": 0.060,
                "Onion": 0.030,
            },
            "Lemon Rice": {
                "Rice": 0.180,
                "Cooking Oil": 0.020,
            },
            "Medu Vada": {
                "Urad Dal": 0.060,
                "Cooking Oil": 0.020,
            },
            "Filter Coffee": {
                "Milk": 0.150,
                "Coffee Powder": 0.015,
                "Sugar": 0.010,
            },
        }

        food_costs = {}

        for item_name, recipe in recipes.items():

            total_cost = Decimal("0")

            for ingredient_name, quantity in recipe.items():

                ingredient = ingredients[ingredient_name]
                qty = Decimal(str(quantity))

                recipe_item = RecipeItem(
                    menu_item_id=menu_items[item_name].id,
                    ingredient_id=ingredient.id,
                    quantity=qty
                )

                db.session.add(recipe_item)

                total_cost += qty * ingredient.cost_per_unit

            food_costs[item_name] = total_cost.quantize(
                Decimal("0.0001")
            )

        # ==========================
        # 6. SALES CHANNELS
        # ==========================

        channel_data = [
            ("Offline POS", "POS", 0),
            ("Swiggy", "SWIGGY", 25),
            ("Zomato", "ZOMATO", 25),
            ("Own Website", "WEBSITE", 0),
        ]

        channels = {}

        for name, code, commission in channel_data:

            channel = SalesChannel(
                name=name,
                code=code,
                commission_rate=money(commission)
            )

            db.session.add(channel)
            channels[code] = channel

        db.session.flush()

        # ==========================
        # 7. GENERATE SAMPLE ORDERS
        # ==========================

        now = datetime.now(timezone.utc)

        for i in range(1, 501):

            channel_code = random.choices(
                ["POS", "SWIGGY", "ZOMATO", "WEBSITE"],
                weights=[45, 25, 25, 5],
                k=1
            )[0]

            channel = channels[channel_code]

            order_date = now - timedelta(
                days=random.randint(0, 29),
                seconds=random.randint(0, 86399)
            )

            selected_items = random.sample(
                list(menu_items.keys()),
                random.randint(1, 4)
            )

            gross_amount = Decimal("0")
            order_lines = []

            for item_name in selected_items:

                item = menu_items[item_name]
                quantity = random.randint(1, 3)
                unit_price = item.selling_price

                gross_amount += unit_price * quantity

                order_lines.append({
                    "menu_item_id": item.id,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "unit_food_cost": food_costs[item_name]
                })

            discount_rate = random.choice([0, 0, 5, 10])

            discount = money(
                gross_amount * Decimal(discount_rate) / 100
            )

            net_sales = gross_amount - discount

            commission = money(
                net_sales * channel.commission_rate / 100
            )

            if channel_code == "POS":

                order_type = random.choice(
                    ["DINE_IN", "TAKEAWAY"]
                )

            else:
                order_type = "DELIVERY"

            packaging = money(
                10 if order_type != "DINE_IN" else 0
            )

            order = Order(
                restaurant_id=restaurant.id,
                channel_id=channel.id,
                external_order_id=f"DEMO-{i:05d}",
                order_type=order_type,
                order_date=order_date,
                status="COMPLETED",
                gross_amount=gross_amount,
                discount_amount=discount,
                tax_amount=Decimal("0.00"),
                commission_amount=commission,
                packaging_cost=packaging
            )

            db.session.add(order)
            db.session.flush()

            for line in order_lines:

                order_item = OrderItem(
                    order_id=order.id,
                    **line
                )

                db.session.add(order_item)

        db.session.commit()

        print("FoodPulse database seeded successfully!")
        print(f"Restaurants: {Restaurant.query.count()}")
        print(f"Categories: {Category.query.count()}")
        print(f"Menu items: {MenuItem.query.count()}")
        print(f"Ingredients: {Ingredient.query.count()}")
        print(f"Recipes: {RecipeItem.query.count()}")
        print(f"Inventory records: {Inventory.query.count()}")
        print(f"Stock movements: {StockMovement.query.count()}")
        print(f"Sales channels: {SalesChannel.query.count()}")
        print(f"Orders: {Order.query.count()}")
        print(f"Order items: {OrderItem.query.count()}")

    except Exception:

        db.session.rollback()
        raise


if __name__ == "__main__":

    with app.app_context():
        seed_database()
