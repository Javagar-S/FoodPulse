
BEGIN;

-- DIMENSION TABLES

CREATE TABLE IF NOT EXISTS core.dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE UNIQUE NOT NULL,
    day_name TEXT,
    month_number INTEGER,
    month_name TEXT,
    quarter INTEGER,
    year INTEGER,
    is_weekend BOOLEAN
);

CREATE TABLE IF NOT EXISTS core.dim_channel (
    channel_id BIGINT PRIMARY KEY,
    channel_name TEXT NOT NULL,
    channel_code TEXT,
    commission_rate NUMERIC(5,2),
    is_active BOOLEAN
);

CREATE TABLE IF NOT EXISTS core.dim_menu_item (
    menu_item_id BIGINT PRIMARY KEY,
    restaurant_id BIGINT NOT NULL,
    dish_name TEXT NOT NULL,
    sku TEXT,
    category_name TEXT,
    selling_price NUMERIC(12,2),
    is_active BOOLEAN
);

CREATE TABLE IF NOT EXISTS core.dim_ingredient (
    ingredient_id BIGINT PRIMARY KEY,
    ingredient_name TEXT NOT NULL,
    unit TEXT,
    cost_per_unit NUMERIC(12,4),
    is_active BOOLEAN
);


-- ORDER FACT

CREATE TABLE IF NOT EXISTS core.fact_orders (
    order_id BIGINT PRIMARY KEY,
    restaurant_id BIGINT NOT NULL,
    date_key INTEGER REFERENCES core.dim_date(date_key),
    channel_id BIGINT REFERENCES core.dim_channel(channel_id),

    external_order_id TEXT,
    order_type TEXT,
    order_date TIMESTAMPTZ,
    status TEXT,

    gross_sales NUMERIC(18,2),
    discounts NUMERIC(18,2),
    net_sales NUMERIC(18,2),
    tax_amount NUMERIC(18,2),

    commission NUMERIC(18,2),
    packaging_cost NUMERIC(18,2),
    food_cost NUMERIC(18,4),

    contribution_profit NUMERIC(18,4),
    contribution_margin NUMERIC(18,4)
);


-- ORDER ITEM FACT

CREATE TABLE IF NOT EXISTS core.fact_order_items (
    order_item_id BIGINT PRIMARY KEY,

    order_id BIGINT
        REFERENCES core.fact_orders(order_id),

    menu_item_id BIGINT
        REFERENCES core.dim_menu_item(menu_item_id),

    date_key INTEGER
        REFERENCES core.dim_date(date_key),

    channel_id BIGINT
        REFERENCES core.dim_channel(channel_id),

    restaurant_id BIGINT NOT NULL,

    quantity INTEGER,
    unit_price NUMERIC(12,2),
    unit_food_cost NUMERIC(12,4),

    gross_sales NUMERIC(18,2),
    allocated_discount NUMERIC(24,8),
    net_sales NUMERIC(24,8),
    food_cost NUMERIC(18,4),
    allocated_commission NUMERIC(24,8),
    allocated_packaging NUMERIC(24,8),
    contribution_profit NUMERIC(24,8)
);


-- INVENTORY FACT

CREATE TABLE IF NOT EXISTS core.fact_inventory (
    inventory_id BIGINT PRIMARY KEY,

    ingredient_id BIGINT
        REFERENCES core.dim_ingredient(ingredient_id),

    current_stock NUMERIC(12,4),
    reorder_level NUMERIC(12,4),
    stock_value NUMERIC(24,8),
    is_low_stock BOOLEAN,
    updated_at TIMESTAMPTZ
);


-- STOCK MOVEMENT FACT

CREATE TABLE IF NOT EXISTS core.fact_stock_movements (
    movement_id BIGINT PRIMARY KEY,

    ingredient_id BIGINT
        REFERENCES core.dim_ingredient(ingredient_id),

    date_key INTEGER
        REFERENCES core.dim_date(date_key),

    movement_type TEXT,
    quantity NUMERIC(12,4),
    unit_cost NUMERIC(12,4),
    movement_cost NUMERIC(24,8),
    created_at TIMESTAMPTZ
);


-- INDEXES

CREATE INDEX IF NOT EXISTS idx_fact_orders_date
ON core.fact_orders(date_key);

CREATE INDEX IF NOT EXISTS idx_fact_orders_channel
ON core.fact_orders(channel_id);

CREATE INDEX IF NOT EXISTS idx_fact_orders_restaurant
ON core.fact_orders(restaurant_id);

CREATE INDEX IF NOT EXISTS idx_fact_items_menu
ON core.fact_order_items(menu_item_id);

CREATE INDEX IF NOT EXISTS idx_fact_items_order
ON core.fact_order_items(order_id);

CREATE INDEX IF NOT EXISTS idx_fact_items_date
ON core.fact_order_items(date_key);

CREATE INDEX IF NOT EXISTS idx_stock_movements_date
ON core.fact_stock_movements(date_key);

COMMIT;
