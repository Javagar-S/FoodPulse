"""Read-only analytical queries against the FoodPulse Gold warehouse."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal

from sqlalchemy import text

from app.warehouse import warehouse_engine


def serialize_value(value):

    if isinstance(value, Decimal):
        return float(value)

    if hasattr(value, "isoformat"):
        return value.isoformat()

    return value


def query_all(sql, params=None):

    with warehouse_engine.connect() as connection:

        rows = connection.execute(
            text(sql),
            params or {}
        ).mappings().all()

        return [
            {
                key: serialize_value(value)
                for key, value in row.items()
            }
            for row in rows
        ]


def query_one(sql, params=None):

    rows = query_all(sql, params)

    return rows[0] if rows else {}


def get_date_params(restaurant_id, days):

    today = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).date()

    start_date = today - timedelta(
        days=days - 1
    )

    return {
        "restaurant_id": restaurant_id,
        "start_date": start_date,
        "end_date": today
    }


def get_summary(restaurant_id, days=30):

    params = get_date_params(
        restaurant_id, days
    )

    return query_one("""
        SELECT
            COALESCE(SUM(total_orders), 0)
                AS total_orders,

            COALESCE(SUM(gross_sales), 0)
                AS gross_sales,

            COALESCE(SUM(total_discounts), 0)
                AS total_discounts,

            COALESCE(SUM(net_sales), 0)
                AS net_sales,

            COALESCE(SUM(total_food_cost), 0)
                AS total_food_cost,

            COALESCE(SUM(total_commission), 0)
                AS total_commission,

            COALESCE(SUM(total_packaging_cost), 0)
                AS total_packaging_cost,

            COALESCE(SUM(contribution_profit), 0)
                AS contribution_profit,

            ROUND(
                SUM(contribution_profit) * 100
                / NULLIF(SUM(net_sales), 0),
                2
            ) AS contribution_margin,

            ROUND(
                SUM(net_sales)
                / NULLIF(SUM(total_orders), 0),
                2
            ) AS average_order_value

        FROM analytics.vw_daily_sales

        WHERE restaurant_id = :restaurant_id

        AND sales_date BETWEEN
            :start_date AND :end_date

    """, params)


def get_trends(restaurant_id, days=30):

    params = get_date_params(
        restaurant_id, days
    )

    return query_all("""
        SELECT
            d.sales_date,

            COALESCE(s.total_orders, 0)
                AS total_orders,

            COALESCE(s.net_sales, 0)
                AS net_sales,

            COALESCE(s.contribution_profit, 0)
                AS contribution_profit

        FROM (
            SELECT day::date AS sales_date
            FROM generate_series(
                CAST(:start_date AS date),
                CAST(:end_date AS date),
                INTERVAL '1 day'
            ) AS series(day)
        ) d

        LEFT JOIN analytics.vw_daily_sales s
            ON d.sales_date = s.sales_date

            AND s.restaurant_id = :restaurant_id

        ORDER BY d.sales_date

    """, params)


def get_channels(restaurant_id, days=30):

    params = get_date_params(
        restaurant_id, days
    )

    return query_all("""
        SELECT
            channel_id,
            channel_name,
            channel_code,

            SUM(total_orders) AS total_orders,

            ROUND(SUM(net_sales), 2)
                AS net_sales,

            ROUND(SUM(total_commission), 2)
                AS total_commission,

            ROUND(SUM(contribution_profit), 2)
                AS contribution_profit,

            ROUND(
                SUM(contribution_profit) * 100
                / NULLIF(SUM(net_sales), 0),
                2
            ) AS contribution_margin

        FROM analytics.vw_channel_performance

        WHERE restaurant_id = :restaurant_id

        AND sales_date BETWEEN
            :start_date AND :end_date

        GROUP BY
            channel_id,
            channel_name,
            channel_code

        ORDER BY contribution_profit DESC

    """, params)


def get_dishes(restaurant_id, days=30):

    params = get_date_params(
        restaurant_id, days
    )

    return query_all("""
        SELECT
            menu_item_id,
            dish_name,
            sku,
            category_name,

            SUM(quantity_sold) AS quantity_sold,

            ROUND(SUM(net_sales), 2)
                AS net_sales,

            ROUND(SUM(total_food_cost), 2)
                AS total_food_cost,

            ROUND(SUM(contribution_profit), 2)
                AS contribution_profit,

            ROUND(
                SUM(contribution_profit) * 100
                / NULLIF(SUM(net_sales), 0),
                2
            ) AS contribution_margin

        FROM analytics.vw_dish_performance

        WHERE restaurant_id = :restaurant_id

        AND sales_date BETWEEN
            :start_date AND :end_date

        GROUP BY
            menu_item_id,
            dish_name,
            sku,
            category_name

        ORDER BY contribution_profit DESC

    """, params)


def get_categories(restaurant_id, days=30):

    params = get_date_params(
        restaurant_id, days
    )

    return query_all("""
        SELECT
            category_name,

            SUM(quantity_sold) AS quantity_sold,

            ROUND(SUM(net_sales), 2)
                AS net_sales,

            ROUND(SUM(contribution_profit), 2)
                AS contribution_profit

        FROM analytics.vw_category_performance

        WHERE restaurant_id = :restaurant_id

        AND sales_date BETWEEN
            :start_date AND :end_date

        GROUP BY category_name

        ORDER BY net_sales DESC

    """, params)


def get_inventory():

    return query_all("""
        SELECT *
        FROM analytics.vw_inventory_status
        ORDER BY
            is_low_stock DESC,
            ingredient_name
    """)


def get_wastage(days=30):

    params = get_date_params(None, days)

    return query_all("""
        SELECT
            ingredient_id,
            ingredient_name,
            unit,

            SUM(wastage_events) AS wastage_events,

            SUM(wasted_quantity) AS wasted_quantity,

            ROUND(SUM(wastage_cost), 2)
                AS wastage_cost

        FROM analytics.vw_wastage_analysis

        WHERE wastage_date BETWEEN
            :start_date AND :end_date

        GROUP BY
            ingredient_id,
            ingredient_name,
            unit

        ORDER BY wastage_cost DESC

    """, params)


def get_pipeline_history():

    return query_all("""
        SELECT *
        FROM analytics.vw_pipeline_history

        ORDER BY loaded_at DESC NULLS LAST

        LIMIT 20
    """)


def get_freshness():

    return query_one("""
        SELECT *
        FROM analytics.vw_data_freshness
    """)
