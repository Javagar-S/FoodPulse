from datetime import datetime, timedelta, timezone, time
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db

from app.models import (
    Order,
    OrderItem,
    MenuItem,
    SalesChannel,
    Ingredient,
    Inventory,
    StockMovement
)


ZERO = Decimal("0")

RESTAURANT_TZ = timezone(
    timedelta(hours=5, minutes=30)
)


def number(value):

    return round(float(value or 0), 2)


def percentage(value, total):

    if not total:
        return None

    return round(float(value / total * 100), 2)


def get_date_range(days=30):

    today = datetime.now(RESTAURANT_TZ).date()

    start = datetime.combine(
        today - timedelta(days=days - 1),
        time.min,
        tzinfo=RESTAURANT_TZ
    )

    end = datetime.combine(
        today + timedelta(days=1),
        time.min,
        tzinfo=RESTAURANT_TZ
    )

    return start, end


def order_filters(restaurant_id, start, end):

    return (
        Order.restaurant_id == restaurant_id,
        Order.status == "COMPLETED",
        Order.order_date >= start,
        Order.order_date < end
    )


def order_food_cost_subquery():

    return (
        db.select(
            OrderItem.order_id,
            func.sum(
                OrderItem.quantity
                * OrderItem.unit_food_cost
            ).label("food_cost")
        )
        .group_by(OrderItem.order_id)
        .subquery()
    )


# =====================================
# 1. DASHBOARD SUMMARY
# =====================================

def get_dashboard_summary(restaurant_id, days):

    start, end = get_date_range(days)

    food = order_food_cost_subquery()

    statement = (
        db.select(
            func.count(Order.id).label("orders"),

            func.coalesce(
                func.sum(Order.gross_amount), 0
            ).label("gross_sales"),

            func.coalesce(
                func.sum(Order.discount_amount), 0
            ).label("discounts"),

            func.coalesce(
                func.sum(Order.commission_amount), 0
            ).label("commissions"),

            func.coalesce(
                func.sum(Order.packaging_cost), 0
            ).label("packaging"),

            func.coalesce(
                func.sum(food.c.food_cost), 0
            ).label("food_cost")
        )
        .outerjoin(
            food,
            food.c.order_id == Order.id
        )
        .where(
            *order_filters(
                restaurant_id, start, end
            )
        )
    )

    row = db.session.execute(statement).one()

    net_sales = (
        row.gross_sales - row.discounts
    )

    contribution_profit = (
        net_sales
        - row.commissions
        - row.packaging
        - row.food_cost
    )

    wastage_cost = db.session.scalar(
        db.select(
            func.coalesce(
                func.sum(
                    StockMovement.quantity
                    * StockMovement.unit_cost
                ), 0
            )
        )
        .where(
            StockMovement.movement_type == "WASTAGE",
            StockMovement.created_at >= start,
            StockMovement.created_at < end
        )
    )

    inventory_value = db.session.scalar(
        db.select(
            func.coalesce(
                func.sum(
                    Inventory.current_stock
                    * Ingredient.cost_per_unit
                ), 0
            )
        )
        .join(
            Ingredient,
            Inventory.ingredient_id == Ingredient.id
        )
        .where(
            Ingredient.is_active.is_(True)
        )
    )

    low_stock_count = db.session.scalar(
        db.select(func.count(Ingredient.id))
        .outerjoin(
            Inventory,
            Inventory.ingredient_id == Ingredient.id
        )
        .where(
            Ingredient.is_active.is_(True),
            func.coalesce(Inventory.current_stock, 0)
            <= func.coalesce(Inventory.reorder_level, 0)
        )
    )

    profit_after_wastage = (
        contribution_profit - wastage_cost
    )

    return {
        "period_days": days,
        "start_date": start.date().isoformat(),
        "end_date": (
            end.date() - timedelta(days=1)
        ).isoformat(),

        "total_orders": row.orders,

        "gross_sales": number(row.gross_sales),
        "discounts": number(row.discounts),
        "net_sales": number(net_sales),

        "commissions": number(row.commissions),
        "packaging_cost": number(row.packaging),
        "food_cost": number(row.food_cost),

        "contribution_profit": number(
            contribution_profit
        ),

        "contribution_margin": percentage(
            contribution_profit,
            net_sales
        ),

        "food_cost_percentage": percentage(
            row.food_cost,
            net_sales
        ),

        "average_order_value": number(
            net_sales / row.orders
            if row.orders else ZERO
        ),

        "wastage_cost": number(wastage_cost),

        "profit_after_wastage": number(
            profit_after_wastage
        ),

        "inventory_value": number(
            inventory_value
        ),

        "low_stock_count": low_stock_count
    }


# =====================================
# 2. DAILY SALES TRENDS
# =====================================

def get_daily_trends(restaurant_id, days):

    start, end = get_date_range(days)

    food = order_food_cost_subquery()

    day = func.date(
        func.timezone(
            "Asia/Kolkata",
            Order.order_date
        )
    )

    net = (
        Order.gross_amount
        - Order.discount_amount
    )

    profit = (
        net
        - Order.commission_amount
        - Order.packaging_cost
        - func.coalesce(food.c.food_cost, 0)
    )

    statement = (
        db.select(
            day.label("date"),
            func.count(Order.id).label("orders"),
            func.sum(net).label("net_sales"),
            func.sum(profit).label("profit")
        )
        .outerjoin(
            food,
            food.c.order_id == Order.id
        )
        .where(
            *order_filters(
                restaurant_id, start, end
            )
        )
        .group_by(day)
        .order_by(day)
    )

    rows = db.session.execute(statement).all()

    daily_map = {
        row.date: row for row in rows
    }

    data = []

    for offset in range(days):

        current_date = (
            start.date() + timedelta(days=offset)
        )

        row = daily_map.get(current_date)

        data.append({
            "date": current_date.isoformat(),
            "orders": row.orders if row else 0,
            "net_sales": number(
                row.net_sales if row else 0
            ),
            "contribution_profit": number(
                row.profit if row else 0
            )
        })

    return data


# =====================================
# 3. CHANNEL PERFORMANCE
# =====================================

def get_channel_performance(restaurant_id, days):

    start, end = get_date_range(days)

    food = order_food_cost_subquery()

    net = (
        Order.gross_amount
        - Order.discount_amount
    )

    profit = (
        net
        - Order.commission_amount
        - Order.packaging_cost
        - func.coalesce(food.c.food_cost, 0)
    )

    statement = (
        db.select(
            SalesChannel.name,
            SalesChannel.code,

            func.count(Order.id).label("orders"),

            func.sum(
                Order.gross_amount
            ).label("gross_sales"),

            func.sum(net).label("net_sales"),

            func.sum(
                Order.commission_amount
            ).label("commissions"),

            func.sum(
                Order.packaging_cost
            ).label("packaging"),

            func.sum(
                func.coalesce(food.c.food_cost, 0)
            ).label("food_cost"),

            func.sum(profit).label("profit")
        )
        .join(
            SalesChannel,
            Order.channel_id == SalesChannel.id
        )
        .outerjoin(
            food,
            food.c.order_id == Order.id
        )
        .where(
            *order_filters(
                restaurant_id, start, end
            )
        )
        .group_by(
            SalesChannel.id,
            SalesChannel.name,
            SalesChannel.code
        )
        .order_by(func.sum(net).desc())
    )

    rows = db.session.execute(statement).all()

    return [
        {
            "channel": row.name,
            "channel_code": row.code,
            "orders": row.orders,
            "gross_sales": number(row.gross_sales),
            "net_sales": number(row.net_sales),
            "commissions": number(row.commissions),
            "packaging_cost": number(row.packaging),
            "food_cost": number(row.food_cost),

            "contribution_profit": number(
                row.profit
            ),

            "contribution_margin": percentage(
                row.profit,
                row.net_sales
            ),

            "average_order_value": number(
                row.net_sales / row.orders
            )
        }
        for row in rows
    ]


# =====================================
# 4. DISH PERFORMANCE
# =====================================

def get_dish_performance(restaurant_id, days):

    start, end = get_date_range(days)

    line_sales = (
        OrderItem.quantity
        * OrderItem.unit_price
    )

    line_food_cost = (
        OrderItem.quantity
        * OrderItem.unit_food_cost
    )

    # Allocate order-level charges according
    # to each item's share of gross order sales.

    share = func.coalesce(
        line_sales
        / func.nullif(Order.gross_amount, 0),
        0
    )

    allocated_discount = (
        share * Order.discount_amount
    )

    allocated_commission = (
        share * Order.commission_amount
    )

    allocated_packaging = (
        share * Order.packaging_cost
    )

    net_sales = (
        line_sales - allocated_discount
    )

    profit = (
        net_sales
        - line_food_cost
        - allocated_commission
        - allocated_packaging
    )

    statement = (
        db.select(
            MenuItem.id,
            MenuItem.name,
            MenuItem.sku,

            func.sum(
                OrderItem.quantity
            ).label("quantity_sold"),

            func.sum(
                line_sales
            ).label("gross_sales"),

            func.sum(
                net_sales
            ).label("net_sales"),

            func.sum(
                line_food_cost
            ).label("food_cost"),

            func.sum(
                profit
            ).label("profit")
        )
        .select_from(OrderItem)
        .join(
            Order,
            OrderItem.order_id == Order.id
        )
        .join(
            MenuItem,
            OrderItem.menu_item_id == MenuItem.id
        )
        .where(
            *order_filters(
                restaurant_id, start, end
            )
        )
        .group_by(
            MenuItem.id,
            MenuItem.name,
            MenuItem.sku
        )
        .order_by(func.sum(profit).desc())
    )

    rows = db.session.execute(statement).all()

    return [
        {
            "menu_item_id": row.id,
            "name": row.name,
            "sku": row.sku,
            "quantity_sold": row.quantity_sold,
            "gross_sales": number(row.gross_sales),
            "net_sales": number(row.net_sales),
            "food_cost": number(row.food_cost),

            "contribution_profit": number(
                row.profit
            ),

            "contribution_margin": percentage(
                row.profit,
                row.net_sales
            ),

            "food_cost_percentage": percentage(
                row.food_cost,
                row.net_sales
            )
        }
        for row in rows
    ]


# =====================================
# 5. RULE-BASED BUSINESS INSIGHTS
# =====================================

def get_business_insights(restaurant_id, days):

    summary = get_dashboard_summary(
        restaurant_id, days
    )

    channels = get_channel_performance(
        restaurant_id, days
    )

    dishes = get_dish_performance(
        restaurant_id, days
    )

    insights = []

    if summary["total_orders"] == 0:

        insights.append({
            "type": "INFO",
            "category": "SALES",
            "title": "No sales recorded",
            "message": (
                "No completed orders were found "
                "for the selected period."
            )
        })

    if summary["low_stock_count"] > 0:

        insights.append({
            "type": "WARNING",
            "category": "INVENTORY",
            "title": "Low-stock alert",
            "message": (
                f"{summary['low_stock_count']} "
                "ingredients require attention."
            )
        })

    if summary["wastage_cost"] > 0:

        insights.append({
            "type": "WARNING",
            "category": "WASTAGE",
            "title": "Food wastage detected",
            "message": (
                f"Recorded wastage cost is "
                f"INR {summary['wastage_cost']:.2f} "
                f"over the selected period."
            )
        })

    profitable_channels = [
        channel for channel in channels
        if channel["contribution_margin"] is not None
        and channel["contribution_profit"] > 0
    ]

    if profitable_channels:

        best_channel = max(
            profitable_channels,
            key=lambda x: x["contribution_margin"]
        )

        insights.append({
            "type": "SUCCESS",
            "category": "CHANNEL",
            "title": "Highest channel margin",
            "message": (
                f"{best_channel['channel']} has "
                f"a contribution margin of "
                f"{best_channel['contribution_margin']:.2f}%."
            )
        })

    profitable_dishes = [
        dish for dish in dishes
        if dish["contribution_profit"] > 0
    ]

    if profitable_dishes:

        best_dish = max(
            profitable_dishes,
            key=lambda x: x["contribution_profit"]
        )

        insights.append({
            "type": "SUCCESS",
            "category": "MENU",
            "title": "Top profitable dish",
            "message": (
                f"{best_dish['name']} generated "
                f"INR "
                f"{best_dish['contribution_profit']:.2f} "
                "in estimated contribution profit."
            )
        })

    for dish in dishes:

        cost_percentage = dish["food_cost_percentage"]

        if (
            cost_percentage is not None
            and cost_percentage > 40
        ):

            insights.append({
                "type": "WARNING",
                "category": "FOOD_COST",
                "title": f"High food cost: {dish['name']}",
                "message": (
                    f"Food cost represents "
                    f"{cost_percentage:.2f}% of "
                    "the dish's net sales."
                )
            })

    if (
        summary["total_orders"] > 0
        and summary["profit_after_wastage"] < 0
    ):

        insights.append({
            "type": "WARNING",
            "category": "PROFIT",
            "title": "Negative contribution",
            "message": (
                "Recorded variable costs and wastage "
                "exceed net sales."
            )
        })

    return insights

