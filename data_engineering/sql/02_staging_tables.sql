
BEGIN;

-- 1. Categories

CREATE TABLE IF NOT EXISTS staging.categories (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    is_active BOOLEAN
);

-- 2. Menu items

CREATE TABLE IF NOT EXISTS staging.menu_items (
    id BIGINT PRIMARY KEY,
    restaurant_id BIGINT NOT NULL,
    category_id BIGINT NOT NULL,
    name TEXT NOT NULL,
    sku TEXT NOT NULL,
    description TEXT,
    selling_price NUMERIC(12,2),
    is_active BOOLEAN,
    created_at TIMESTAMPTZ
);

-- 3. Ingredients

CREATE TABLE IF NOT EXISTS staging.ingredients (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    unit TEXT,
    cost_per_unit NUMERIC(12,4),
    is_active BOOLEAN,
    created_at TIMESTAMPTZ
);

-- 4. Recipe items

CREATE TABLE IF NOT EXISTS staging.recipe_items (
    id BIGINT PRIMARY KEY,
    menu_item_id BIGINT NOT NULL,
    ingredient_id BIGINT NOT NULL,
    quantity NUMERIC(12,4)
);

-- 5. Inventory

CREATE TABLE IF NOT EXISTS staging.inventory (
    id BIGINT PRIMARY KEY,
    ingredient_id BIGINT NOT NULL,
    current_stock NUMERIC(12,4),
    reorder_level NUMERIC(12,4),
    updated_at TIMESTAMPTZ
);

-- 6. Stock movements

CREATE TABLE IF NOT EXISTS staging.stock_movements (
    id BIGINT PRIMARY KEY,
    ingredient_id BIGINT NOT NULL,
    movement_type TEXT,
    quantity NUMERIC(12,4),
    unit_cost NUMERIC(12,4),
    reference TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ
);

-- 7. Sales channels

CREATE TABLE IF NOT EXISTS staging.sales_channels (
    id BIGINT PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT NOT NULL,
    commission_rate NUMERIC(5,2),
    is_active BOOLEAN
);

-- 8. Orders

CREATE TABLE IF NOT EXISTS staging.orders (
    id BIGINT PRIMARY KEY,
    restaurant_id BIGINT NOT NULL,
    channel_id BIGINT NOT NULL,
    external_order_id TEXT,
    order_type TEXT,
    order_date TIMESTAMPTZ,
    status TEXT,
    gross_amount NUMERIC(12,2),
    discount_amount NUMERIC(12,2),
    tax_amount NUMERIC(12,2),
    commission_amount NUMERIC(12,2),
    packaging_cost NUMERIC(12,2),
    created_at TIMESTAMPTZ
);

-- 9. Order items

CREATE TABLE IF NOT EXISTS staging.order_items (
    id BIGINT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    menu_item_id BIGINT NOT NULL,
    quantity INTEGER,
    unit_price NUMERIC(12,2),
    unit_food_cost NUMERIC(12,4)
);

COMMIT;
