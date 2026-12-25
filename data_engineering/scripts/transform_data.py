import os
import io
import json

from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .s3_client import get_s3_client, BUCKET_NAME


REQUIRED_COLUMNS = {
    "categories": set('id name is_active'.split()),
    "ingredients": set('id name unit cost_per_unit is_active created_at'.split()),
    "inventory": set('id ingredient_id current_stock reorder_level updated_at'.split()),
    "menu_items": set('id restaurant_id category_id name sku selling_price is_active created_at'.split()),
    "order_items": set('id order_id menu_item_id quantity unit_price unit_food_cost'.split()),
    "orders": set('id restaurant_id channel_id external_order_id order_type order_date status gross_amount discount_amount tax_amount commission_amount packaging_cost created_at'.split()),
    "recipe_items": set('id menu_item_id ingredient_id quantity'.split()),
    "sales_channels": set('id name code commission_rate is_active'.split()),
    "stock_movements": set('id ingredient_id movement_type quantity unit_cost created_at'.split()),
}

NULLABLE_COLUMNS = {'categories': {'description'}, 'menu_items': {'description'}, 'stock_movements': {'notes', 'reference'}}


MONEY_COLUMNS = {
    "selling_price",
    "gross_amount",
    "discount_amount",
    "commission_amount",
    "packaging_cost",
    "tax_amount",
    "unit_price",
    "commission_rate"
}


DECIMAL_COLUMNS = {
    "quantity",
    "cost_per_unit",
    "unit_food_cost",
    "unit_cost",
    "current_stock",
    "reorder_level"
}


DATE_COLUMNS = {
    "created_at",
    "updated_at",
    "order_date"
}


RELATIONSHIPS = {
    "menu_items": [
        ("category_id", "categories")
    ],
    "recipe_items": [
        ("menu_item_id", "menu_items"),
        ("ingredient_id", "ingredients")
    ],
    "inventory": [
        ("ingredient_id", "ingredients")
    ],
    "stock_movements": [
        ("ingredient_id", "ingredients")
    ],
    "orders": [
        ("channel_id", "sales_channels")
    ],
    "order_items": [
        ("order_id", "orders"),
        ("menu_item_id", "menu_items")
    ]
}


def read_csv(client, object_key):

    response = client.get_object(
        Bucket=BUCKET_NAME,
        Key=object_key
    )

    with response["Body"] as body:

        return pd.read_csv(
            io.BytesIO(body.read()),
            dtype=str,
            keep_default_na=False
        )


def parse_decimal(value, scale, precision):

    try:

        number = Decimal(str(value))

        if not number.is_finite() or number < 0:
            raise ValueError("Invalid amount")

        rounded = number.quantize(
            Decimal("1").scaleb(-scale)
        )

        if rounded != number:
            raise ValueError("Invalid decimal precision")

        if rounded >= Decimal(10) ** (precision - scale):
            raise ValueError("Amount exceeds allowed range")

        return rounded

    except (InvalidOperation, ValueError):

        raise ValueError(f"Invalid decimal: {value}")


def get_column_type(table_name, column):

    if column == "quantity" and table_name == "order_items":
        return pa.int64()

    if column == "id" or (
        column.endswith("_id")
        and column != "external_order_id"
    ):
        return pa.int64()

    if column == "commission_rate":
        return pa.decimal128(5, 2)

    if column in MONEY_COLUMNS:
        return pa.decimal128(12, 2)

    if column in DECIMAL_COLUMNS:
        return pa.decimal128(12, 4)

    if column in DATE_COLUMNS:
        return pa.timestamp("us", tz="UTC")

    if column == "is_active":
        return pa.bool_()

    return pa.string()


def convert_value(value, data_type):

    value = str(value).strip()

    if pa.types.is_integer(data_type):

        number = int(value)

        if number <= 0 or number >= 2**63:
            raise ValueError("Invalid positive integer")

        return number

    if pa.types.is_decimal(data_type):

        return parse_decimal(
            value,
            data_type.scale,
            data_type.precision
        )

    if pa.types.is_timestamp(data_type):

        timestamp = pd.to_datetime(
            value,
            utc=True,
            errors="raise"
        )

        if pd.isna(timestamp):
            raise ValueError("Invalid timestamp")

        return timestamp.to_pydatetime()

    if pa.types.is_boolean(data_type):

        value = value.lower()

        if value in {"true", "t", "1"}:
            return True

        if value in {"false", "f", "0"}:
            return False

        raise ValueError("Invalid boolean")

    return value


def validate_record(table_name, record):

    if table_name == "orders":

        if record["order_type"] not in {"DINE_IN", "TAKEAWAY", "DELIVERY"}:
            raise ValueError("Invalid order type")

        if record["status"] not in {
            "COMPLETED", "PENDING",
            "CANCELLED", "REFUNDED"
        }:
            raise ValueError("Invalid order status")

        if record["discount_amount"] > record["gross_amount"]:
            raise ValueError("Discount exceeds gross sales")

    if table_name in {
        "recipe_items",
        "stock_movements",
        "order_items"
    }:

        if record["quantity"] <= 0:
            raise ValueError("Quantity must be positive")

    if table_name == "sales_channels":

        if record["commission_rate"] > 100:
            raise ValueError("Invalid commission rate")


def clean_table(table_name, df):

    required = REQUIRED_COLUMNS[table_name]

    expected = required | NULLABLE_COLUMNS.get(table_name, set())
    missing = expected - set(df.columns)
    unexpected = set(df.columns) - expected
    if unexpected:
        raise ValueError(f"{table_name}: Unexpected columns {unexpected}")

    if missing:
        raise ValueError(
            f"{table_name}: Missing columns {missing}"
        )

    schema = pa.schema([
        pa.field(
            column,
            get_column_type(table_name, column)
        )
        for column in df.columns
    ])

    valid = []
    rejected = []

    normalized_ids = pd.to_numeric(
        df["id"],
        errors="coerce"
    )

    duplicate_ids = normalized_ids.duplicated(
        keep=False
    )

    for index, row in df.iterrows():

        raw = row.to_dict()

        try:

            if duplicate_ids.loc[index]:
                raise ValueError("Duplicate primary key")

            record = {}

            for field in schema:

                value = str(raw[field.name]).strip()

                if field.name in required and not value:
                    raise ValueError(
                        f"Missing value: {field.name}"
                    )

                if not value:

                    record[field.name] = None

                else:

                    record[field.name] = convert_value(
                        value,
                        field.type
                    )

            validate_record(table_name, record)

            valid.append({
                "record": record,
                "raw": raw
            })

        except (
            ValueError,
            TypeError,
            OverflowError
        ) as error:

            rejected.append({
                **raw,
                "rejection_reason": str(error)
            })

    return valid, rejected, schema


def write_parquet(client, records, schema, key):

    table = pa.Table.from_pylist(
        records,
        schema=schema
    )

    buffer = io.BytesIO()

    pq.write_table(
        table,
        buffer,
        compression="snappy"
    )

    client.put_object(
        Bucket=BUCKET_NAME,
        Key=key,
        Body=buffer.getvalue()
    )

    print(f"Silver file uploaded: {key}")


def validate_and_transform(manifest):

    client = get_s3_client()

    run_id = manifest["run_id"]

    run_date = datetime.fromisoformat(
        manifest["extracted_at"]
    ).strftime("%Y-%m-%d")

    silver_prefix = os.getenv(
        "S3_SILVER_PREFIX", "silver"
    )

    quarantine_prefix = os.getenv(
        "S3_QUARANTINE_PREFIX", "quarantine"
    )

    base_prefix = (
        f"{silver_prefix}/postgres/"
        f"date={run_date}/run_id={run_id}"
    )

    valid_tables = {}
    rejected_tables = {}
    schemas = {}

    if set(manifest["tables"]) != set(REQUIRED_COLUMNS):
        raise ValueError("Incomplete Bronze snapshot")

    # Stage 1: Validate individual tables.

    for name, metadata in manifest["tables"].items():

        df = read_csv(
            client,
            metadata["object_key"]
        )

        if len(df) != metadata["rows"]:
            raise ValueError(
                f"Source row count mismatch: {name}"
            )

        valid, rejected, schema = clean_table(
            name,
            df
        )

        valid_tables[name] = valid
        rejected_tables[name] = rejected
        schemas[name] = schema

    # Stage 2: Validate foreign-key relationships.

    changed = True

    while changed:

        changed = False

        for child, relationships in RELATIONSHIPS.items():

            remaining = []

            for entry in valid_tables[child]:

                reason = None

                for foreign_key, parent in relationships:

                    parent_ids = {
                        item["record"]["id"]
                        for item in valid_tables[parent]
                    }

                    value = entry["record"][foreign_key]

                    if value not in parent_ids:

                        reason = (
                            f"Invalid foreign key: "
                            f"{foreign_key}={value}"
                        )

                        break

                if reason:

                    rejected_tables[child].append({
                        **entry["raw"],
                        "rejection_reason": reason
                    })

                    changed = True

                else:
                    remaining.append(entry)

            valid_tables[child] = remaining

    # Stage 3: Reject incomplete orders.

    bad_order_ids = set()

    for row in rejected_tables["order_items"]:

        try:
            bad_order_ids.add(int(row["order_id"]))
        except (ValueError, TypeError):
            pass

    orders_with_items = {
        entry["record"]["order_id"]
        for entry in valid_tables["order_items"]
    }

    remaining_orders = []
    removed_order_ids = set()

    for entry in valid_tables["orders"]:

        order_id = entry["record"]["id"]

        if (
            order_id in bad_order_ids
            or (entry["record"]["status"] == "COMPLETED"
                and order_id not in orders_with_items)
        ):

            removed_order_ids.add(order_id)

            rejected_tables["orders"].append({
                **entry["raw"],
                "rejection_reason": "Incomplete order"
            })

        else:
            remaining_orders.append(entry)

    valid_tables["orders"] = remaining_orders

    remaining_items = []

    for entry in valid_tables["order_items"]:

        if entry["record"]["order_id"] in removed_order_ids:

            rejected_tables["order_items"].append({
                **entry["raw"],
                "rejection_reason": "Parent order rejected"
            })

        else:
            remaining_items.append(entry)

    valid_tables["order_items"] = remaining_items

    # Stage 4: Upload Silver and Quarantine files.

    report = {
        "run_id": run_id,
        "extracted_at": manifest["extracted_at"],
        "tables": {}
    }

    for name in manifest["tables"]:

        records = [
            entry["record"]
            for entry in valid_tables[name]
        ]

        rejected = rejected_tables[name]

        source_count = manifest["tables"][name]["rows"]

        if source_count != len(records) + len(rejected):
            raise ValueError(
                f"Row reconciliation failed: {name}"
            )

        silver_key = f"{base_prefix}/{name}.parquet"

        write_parquet(
            client,
            records,
            schemas[name],
            silver_key
        )

        quarantine_key = None

        if rejected:

            quarantine_key = (
                f"{quarantine_prefix}/"
                f"run_id={run_id}/"
                f"{name}_rejected.csv"
            )

            rejected_df = pd.DataFrame(rejected)

            client.put_object(
                Bucket=BUCKET_NAME,
                Key=quarantine_key,
                Body=rejected_df.to_csv(
                    index=False
                ).encode("utf-8"),
                ContentType="text/csv"
            )

        report["tables"][name] = {
            "source_rows": source_count,
            "valid_rows": len(records),
            "rejected_rows": len(rejected),
            "object_key": silver_key,
            "quarantine_key": quarantine_key
        }

        print(
            f"{name}: "
            f"source={source_count}, "
            f"valid={len(records)}, "
            f"rejected={len(rejected)}"
        )

    # Stage 5: Publish the validation report last.

    report["total_source_rows"] = sum(v["source_rows"] for v in report["tables"].values())
    report["total_valid_rows"] = sum(v["valid_rows"] for v in report["tables"].values())
    report["total_rejected_rows"] = sum(v["rejected_rows"] for v in report["tables"].values())
    report["completed_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    report["report_key"] = (
        f"{base_prefix}/validation_report.json"
    )

    client.put_object(
        Bucket=BUCKET_NAME,
        Key=report["report_key"],
        Body=json.dumps(
            report,
            indent=2
        ).encode("utf-8"),
        ContentType="application/json"
    )

    print("Silver transformation completed")

    return report
