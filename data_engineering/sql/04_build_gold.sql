
-- Clear the previous Gold snapshot.
-- This runs inside the Python loader transaction.

TRUNCATE TABLE
    core.fact_order_items,
    core.fact_orders,
    core.fact_inventory,
    core.fact_stock_movements,
    core.dim_date,
    core.dim_channel,
    core.dim_menu_item,
    core.dim_ingredient;


-- 1. DATE DIMENSION

INSERT INTO core.dim_date (
    date_key,
    full_date,
    day_name,
    month_number,
    month_name,
    quarter,
    year,
    is_weekend
)
SELECT
    TO_CHAR(d, 'YYYYMMDD')::INTEGER,
    d::DATE,
    TO_CHAR(d, 'FMDay'),
    EXTRACT(MONTH FROM d)::INTEGER,
    TO_CHAR(d, 'FMMonth'),
    EXTRACT(QUARTER FROM d)::INTEGER,
    EXTRACT(YEAR FROM d)::INTEGER,
    EXTRACT(ISODOW FROM d) IN (6, 7)
FROM generate_series(
    TIMESTAMP '2020-01-01',
    TIMESTAMP '2035-12-31',
    INTERVAL '1 day'
) AS dates(d);


-- 2. CHANNEL DIMENSION

INSERT INTO core.dim_channel (
    channel_id,
    channel_name,
    channel_code,
    commission_rate,
    is_active
)
SELECT
    id,
    name,
    code,
    commission_rate,
    is_active
FROM staging.sales_channels;


-- 3. MENU DIMENSION

INSERT INTO core.dim_menu_item (
    menu_item_id,
    restaurant_id,
    dish_name,
    sku,
    category_name,
    selling_price,
    is_active
)
SELECT
    m.id,
    m.restaurant_id,
    m.name,
    m.sku,
    c.name,
    m.selling_price,
    m.is_active
FROM staging.menu_items m
JOIN staging.categories c
    ON m.category_id = c.id;


-- 4. INGREDIENT DIMENSION

INSERT INTO core.dim_ingredient (
    ingredient_id,
    ingredient_name,
    unit,
    cost_per_unit,
    is_active
)
SELECT
    id,
    name,
    unit,
    cost_per_unit,
    is_active
FROM staging.ingredients;


-- 5. ORDER FACT

WITH food_costs AS (
    SELECT
        order_id,
        SUM(quantity * unit_food_cost) AS food_cost
    FROM staging.order_items
    GROUP BY order_id
),
metrics AS (
    SELECT
        o.*,
        o.gross_amount - o.discount_amount AS net_sales,
        COALESCE(f.food_cost, 0) AS food_cost
    FROM staging.orders o
    LEFT JOIN food_costs f
        ON o.id = f.order_id
),
profit AS (
    SELECT *,
        net_sales
        - food_cost
        - commission_amount
        - packaging_cost AS contribution_profit
    FROM metrics
)
INSERT INTO core.fact_orders (
    order_id,
    restaurant_id,
    date_key,
    channel_id,
    external_order_id,
    order_type,
    order_date,
    status,
    gross_sales,
    discounts,
    net_sales,
    tax_amount,
    commission,
    packaging_cost,
    food_cost,
    contribution_profit,
    contribution_margin
)
SELECT
    id,
    restaurant_id,
    TO_CHAR(
        order_date AT TIME ZONE 'Asia/Kolkata',
        'YYYYMMDD'
    )::INTEGER,
    channel_id,
    external_order_id,
    order_type,
    order_date,
    status,
    gross_amount,
    discount_amount,
    net_sales,
    tax_amount,
    commission_amount,
    packaging_cost,
    food_cost,
    contribution_profit,
    CASE
        WHEN net_sales > 0
        THEN contribution_profit * 100 / net_sales
        ELSE NULL
    END
FROM profit;


-- 6. ORDER ITEM FACT

WITH items AS (
    SELECT
        i.id AS order_item_id,
        i.order_id,
        i.menu_item_id,
        i.quantity,
        i.unit_price,
        i.unit_food_cost,

        o.restaurant_id,
        o.date_key,
        o.channel_id,

        i.quantity * i.unit_price AS gross_sales,
        i.quantity * i.unit_food_cost AS food_cost,

        o.discounts,
        o.commission,
        o.packaging_cost,

        SUM(i.quantity * i.unit_price)
            OVER (PARTITION BY i.order_id) AS order_total,

        COUNT(*)
            OVER (PARTITION BY i.order_id) AS line_count

    FROM staging.order_items i
    JOIN core.fact_orders o
        ON i.order_id = o.order_id
),
allocated AS (
    SELECT *,
        CASE
            WHEN order_total > 0
            THEN gross_sales / order_total
            ELSE 1.0 / line_count
        END AS allocation_ratio
    FROM items
)
INSERT INTO core.fact_order_items (
    order_item_id,
    order_id,
    menu_item_id,
    date_key,
    channel_id,
    restaurant_id,
    quantity,
    unit_price,
    unit_food_cost,
    gross_sales,
    allocated_discount,
    net_sales,
    food_cost,
    allocated_commission,
    allocated_packaging,
    contribution_profit
)
SELECT
    order_item_id,
    order_id,
    menu_item_id,
    date_key,
    channel_id,
    restaurant_id,
    quantity,
    unit_price,
    unit_food_cost,
    gross_sales,
    discounts * allocation_ratio,
    gross_sales - discounts * allocation_ratio,
    food_cost,
    commission * allocation_ratio,
    packaging_cost * allocation_ratio,

    gross_sales
        - discounts * allocation_ratio
        - food_cost
        - commission * allocation_ratio
        - packaging_cost * allocation_ratio
FROM allocated;


-- 7. INVENTORY FACT

INSERT INTO core.fact_inventory (
    inventory_id,
    ingredient_id,
    current_stock,
    reorder_level,
    stock_value,
    is_low_stock,
    updated_at
)
SELECT
    i.id,
    i.ingredient_id,
    i.current_stock,
    i.reorder_level,
    i.current_stock * d.cost_per_unit,
    i.current_stock <= i.reorder_level,
    i.updated_at
FROM staging.inventory i
JOIN core.dim_ingredient d
    ON i.ingredient_id = d.ingredient_id;


-- 8. STOCK MOVEMENT FACT

INSERT INTO core.fact_stock_movements (
    movement_id,
    ingredient_id,
    date_key,
    movement_type,
    quantity,
    unit_cost,
    movement_cost,
    created_at
)
SELECT
    id,
    ingredient_id,
    TO_CHAR(
        created_at AT TIME ZONE 'Asia/Kolkata',
        'YYYYMMDD'
    )::INTEGER,
    movement_type,
    quantity,
    unit_cost,
    quantity * unit_cost,
    created_at
FROM staging.stock_movements;
