
BEGIN;

-- =========================================
-- 1. DAILY SALES
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_daily_sales AS
SELECT
    f.restaurant_id,
    d.full_date AS sales_date,

    COUNT(*) AS total_orders,

    SUM(f.gross_sales) AS gross_sales,
    SUM(f.discounts) AS total_discounts,
    SUM(f.net_sales) AS net_sales,

    SUM(f.food_cost) AS total_food_cost,
    SUM(f.commission) AS total_commission,
    SUM(f.packaging_cost) AS total_packaging_cost,

    SUM(f.contribution_profit) AS contribution_profit,

    ROUND(
        SUM(f.contribution_profit) * 100
        / NULLIF(SUM(f.net_sales), 0),
        2
    ) AS contribution_margin,

    ROUND(AVG(f.net_sales), 2)
        AS average_order_value

FROM core.fact_orders f

JOIN core.dim_date d
    ON f.date_key = d.date_key

WHERE f.status = 'COMPLETED'

GROUP BY
    f.restaurant_id,
    d.full_date;


-- =========================================
-- 2. CHANNEL PERFORMANCE
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_channel_performance AS
SELECT
    f.restaurant_id,
    d.full_date AS sales_date,

    c.channel_id,
    c.channel_name,
    c.channel_code,

    COUNT(*) AS total_orders,

    SUM(f.gross_sales) AS gross_sales,
    SUM(f.discounts) AS total_discounts,
    SUM(f.net_sales) AS net_sales,

    SUM(f.food_cost) AS total_food_cost,
    SUM(f.commission) AS total_commission,
    SUM(f.packaging_cost) AS total_packaging_cost,

    SUM(f.contribution_profit) AS contribution_profit,

    ROUND(
        SUM(f.contribution_profit) * 100
        / NULLIF(SUM(f.net_sales), 0),
        2
    ) AS contribution_margin

FROM core.fact_orders f

JOIN core.dim_channel c
    ON f.channel_id = c.channel_id

JOIN core.dim_date d
    ON f.date_key = d.date_key

WHERE f.status = 'COMPLETED'

GROUP BY
    f.restaurant_id,
    d.full_date,
    c.channel_id,
    c.channel_name,
    c.channel_code;


-- =========================================
-- 3. DISH PERFORMANCE
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_dish_performance AS
SELECT
    f.restaurant_id,
    d.full_date AS sales_date,

    m.menu_item_id,
    m.dish_name,
    m.sku,
    m.category_name,

    SUM(f.quantity) AS quantity_sold,

    SUM(f.gross_sales) AS gross_sales,
    SUM(f.allocated_discount) AS total_discounts,
    SUM(f.net_sales) AS net_sales,

    SUM(f.food_cost) AS total_food_cost,
    SUM(f.allocated_commission) AS total_commission,
    SUM(f.allocated_packaging) AS total_packaging_cost,

    SUM(f.contribution_profit) AS contribution_profit,

    ROUND(
        SUM(f.contribution_profit) * 100
        / NULLIF(SUM(f.net_sales), 0),
        2
    ) AS contribution_margin

FROM core.fact_order_items f

JOIN core.dim_menu_item m
    ON f.menu_item_id = m.menu_item_id

JOIN core.dim_date d
    ON f.date_key = d.date_key

JOIN core.fact_orders o
    ON f.order_id = o.order_id

WHERE o.status = 'COMPLETED'

GROUP BY
    f.restaurant_id,
    d.full_date,
    m.menu_item_id,
    m.dish_name,
    m.sku,
    m.category_name;


-- =========================================
-- 4. CATEGORY PERFORMANCE
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_category_performance AS
SELECT
    restaurant_id,
    sales_date,
    category_name,

    SUM(quantity_sold) AS quantity_sold,

    SUM(net_sales) AS net_sales,
    SUM(total_food_cost) AS total_food_cost,

    SUM(contribution_profit) AS contribution_profit,

    ROUND(
        SUM(contribution_profit) * 100
        / NULLIF(SUM(net_sales), 0),
        2
    ) AS contribution_margin

FROM analytics.vw_dish_performance

GROUP BY
    restaurant_id,
    sales_date,
    category_name;


-- =========================================
-- 5. INVENTORY STATUS
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_inventory_status AS
SELECT
    f.inventory_id,
    d.ingredient_id,
    d.ingredient_name,
    d.unit,

    f.current_stock,
    f.reorder_level,

    d.cost_per_unit,
    f.stock_value,

    f.is_low_stock,

    CASE
        WHEN f.current_stock = 0
            THEN 'OUT_OF_STOCK'

        WHEN f.current_stock <= f.reorder_level
            THEN 'LOW_STOCK'

        ELSE 'IN_STOCK'
    END AS stock_status,

    f.updated_at

FROM core.fact_inventory f

JOIN core.dim_ingredient d
    ON f.ingredient_id = d.ingredient_id;


-- =========================================
-- 6. WASTAGE ANALYSIS
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_wastage_analysis AS
SELECT
    d.full_date AS wastage_date,

    i.ingredient_id,
    i.ingredient_name,
    i.unit,

    COUNT(*) AS wastage_events,

    SUM(f.quantity) AS wasted_quantity,

    SUM(f.movement_cost) AS wastage_cost

FROM core.fact_stock_movements f

JOIN core.dim_ingredient i
    ON f.ingredient_id = i.ingredient_id

JOIN core.dim_date d
    ON f.date_key = d.date_key

WHERE f.movement_type = 'WASTAGE'

GROUP BY
    d.full_date,
    i.ingredient_id,
    i.ingredient_name,
    i.unit;


-- =========================================
-- 7. CURRENT RECIPE COSTS
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_recipe_costs AS
SELECT
    m.restaurant_id,
    m.id AS menu_item_id,
    m.name AS dish_name,
    m.sku,

    m.selling_price,

    COUNT(r.id) AS ingredient_count,

    SUM(
        r.quantity * i.cost_per_unit
    ) AS preparation_cost,

    m.selling_price
        - SUM(r.quantity * i.cost_per_unit)
        AS price_less_food_cost,

    ROUND(
        SUM(r.quantity * i.cost_per_unit) * 100
        / NULLIF(m.selling_price, 0),
        2
    ) AS food_cost_percentage

FROM staging.menu_items m

LEFT JOIN staging.recipe_items r
    ON m.id = r.menu_item_id

LEFT JOIN staging.ingredients i
    ON r.ingredient_id = i.id

GROUP BY
    m.restaurant_id,
    m.id,
    m.name,
    m.sku,
    m.selling_price;


-- =========================================
-- 8. PIPELINE HISTORY
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_pipeline_history AS
SELECT
    run_id,
    status,

    source_rows,
    valid_rows,
    rejected_rows,

    ROUND(
        valid_rows::NUMERIC * 100
        / NULLIF(source_rows, 0),
        2
    ) AS data_quality_percentage,

    extracted_at,
    loaded_at,
    error_message

FROM audit.etl_run_log;


-- =========================================
-- 9. DATA FRESHNESS
-- =========================================

CREATE OR REPLACE VIEW analytics.vw_data_freshness AS
SELECT
    run_id,

    extracted_at AS source_snapshot_at,

    loaded_at AS last_refreshed_at,

    ROUND(
        EXTRACT(
            EPOCH FROM (
                CURRENT_TIMESTAMP - extracted_at
            )
        ) / 60,
        2
    ) AS data_age_minutes

FROM audit.etl_run_log

WHERE status = 'SUCCESS'
    AND loaded_at IS NOT NULL
    AND extracted_at IS NOT NULL

ORDER BY loaded_at DESC, run_id DESC

LIMIT 1;


COMMIT;