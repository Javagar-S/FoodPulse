from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    ImportBatch,
    MenuItem,
    SalesChannel,
    Order,
    OrderItem
)


RESTAURANT_TZ = timezone(
    timedelta(hours=5, minutes=30)
)

REQUIRED_COLUMNS = {
    "external_order_id",
    "order_date",
    "sku",
    "quantity",
    "unit_price",
    "unit_food_cost",
    "order_type"
}

OPTIONAL_COLUMNS = {
    "discount_amount",
    "commission_amount",
    "packaging_cost",
    "tax_amount"
}


class ImportError(Exception):
    pass


def read_file(file, mapping):

    extension = Path(file.filename).suffix.lower()

    try:

        if extension == ".csv":

            df = pd.read_csv(
                file.stream,
                dtype=str,
                keep_default_na=False,
                encoding="utf-8-sig",
                nrows=10001
            )

        elif extension == ".xlsx":

            df = pd.read_excel(
                file.stream,
                dtype=str,
                keep_default_na=False,
                engine="openpyxl",
                nrows=10001
            )

        else:
            raise ImportError(
                "Only CSV and XLSX files are supported"
            )

    except ImportError:
        raise

    except Exception as error:
        raise ImportError(
            "Unable to read uploaded file"
        ) from error

    if df.empty:
        raise ImportError("Uploaded file is empty")

    if len(df) > 10000:
        raise ImportError(
            "Maximum 10000 rows per import"
        )

    df.columns = [
        str(column).strip()
        for column in df.columns
    ]

    if not isinstance(mapping, dict):
        raise ImportError("Mapping must be a JSON object")

    for source, target in mapping.items():

        if source not in df.columns:
            raise ImportError(
                f"Unknown source column: {source}"
            )

        if target not in (
            REQUIRED_COLUMNS | OPTIONAL_COLUMNS
        ):
            raise ImportError(
                f"Unknown target column: {target}"
            )

    df = df.rename(columns=mapping)

    if df.columns.duplicated().any():
        raise ImportError("Duplicate mapped columns")

    missing = REQUIRED_COLUMNS - set(df.columns)

    if missing:
        raise ImportError(
            "Missing columns: "
            + ", ".join(sorted(missing))
        )

    for column in OPTIONAL_COLUMNS:

        if column not in df.columns:
            df[column] = "0"

    df["external_order_id"] = (
        df["external_order_id"]
        .astype(str)
        .str.strip()
    )

    df["_row_number"] = range(2, len(df) + 2)

    return df


def parse_amount(value, places=2):

    try:

        amount = Decimal(str(value).strip())

        if not amount.is_finite() or amount < 0:
            raise ValueError()

        rounded = amount.quantize(
            Decimal("1").scaleb(-places)
        )

        if amount != rounded:
            raise ValueError()

        if rounded >= Decimal(10) ** (12 - places):
            raise ValueError()

        return rounded

    except (ValueError, InvalidOperation):

        raise ImportError(
            f"Invalid monetary amount: {value}"
        )


def parse_date(value):

    try:

        result = datetime.fromisoformat(
            str(value).strip()
        )

        if result.tzinfo is None:
            result = result.replace(
                tzinfo=RESTAURANT_TZ
            )

        result = result.astimezone(timezone.utc)

        if result > datetime.now(timezone.utc):
            raise ValueError()

        return result

    except (ValueError, OverflowError):

        raise ImportError(
            f"Invalid or future order date: {value}"
        )


def validate_order(group, menu_map):

    external_id = str(
        group.iloc[0]["external_order_id"]
    ).strip()

    if not external_id or len(external_id) > 100:
        raise ImportError("Invalid external order ID")

    lines = []
    gross = Decimal("0")
    header = None

    for _, row in group.iterrows():

        sku = str(row["sku"]).strip().upper()

        item = menu_map.get(sku)

        if item is None:
            raise ImportError(f"Unknown SKU: {sku}")

        try:
            quantity = int(str(row["quantity"]).strip())

            if not 1 <= quantity <= 100000:
                raise ValueError()

        except ValueError:
            raise ImportError(
                f"Invalid quantity for SKU {sku}"
            )

        price = parse_amount(row["unit_price"])

        food_cost = parse_amount(
            row["unit_food_cost"],
            places=4
        )

        order_type = str(
            row["order_type"]
        ).strip().upper()

        if order_type not in {
            "DINE_IN",
            "TAKEAWAY",
            "DELIVERY"
        }:
            raise ImportError("Invalid order type")

        current_header = {
            "order_date": parse_date(row["order_date"]),
            "order_type": order_type,
            "discount_amount": parse_amount(
                row["discount_amount"] or "0"
            ),
            "commission_amount": parse_amount(
                row["commission_amount"] or "0"
            ),
            "packaging_cost": parse_amount(
                row["packaging_cost"] or "0"
            ),
            "tax_amount": parse_amount(
                row["tax_amount"] or "0"
            )
        }

        if header is None:
            header = current_header

        elif current_header != header:
            raise ImportError(
                "Inconsistent order-level fields"
            )

        gross += price * quantity

        lines.append({
            "menu_item_id": item.id,
            "quantity": quantity,
            "unit_price": price,
            "unit_food_cost": food_cost
        })

    gross = parse_amount(gross)

    if header["discount_amount"] > gross:
        raise ImportError(
            "Discount exceeds gross sales"
        )

    return {
        "external_order_id": external_id,
        "gross_amount": gross,
        **header,
        "items": lines
    }


def process_import(
    file,
    channel_code,
    user,
    mapping,
    preview=False
):

    df = read_file(file, mapping)

    channel = db.session.execute(
        db.select(SalesChannel).where(
            SalesChannel.code == channel_code,
            SalesChannel.is_active.is_(True)
        )
    ).scalar_one_or_none()

    if channel is None:
        raise ImportError("Invalid sales channel")

    menu_items = db.session.execute(
        db.select(MenuItem).where(
            MenuItem.restaurant_id == user.restaurant_id
        )
    ).scalars().all()

    menu_map = {
        item.sku.upper(): item
        for item in menu_items
    }

    existing_ids = set(
        db.session.execute(
            db.select(Order.external_order_id).where(
                Order.restaurant_id == user.restaurant_id,
                Order.channel_id == channel.id,
                Order.external_order_id.in_(
                    df["external_order_id"].unique().tolist()
                )
            )
        ).scalars().all()
    )

    valid_orders = []
    rejected = []
    duplicates = []

    for external_id, group in df.groupby(
        "external_order_id",
        sort=False
    ):

        if external_id in existing_ids:

            duplicates.append(external_id)
            continue

        try:

            order_data = validate_order(
                group,
                menu_map
            )

            valid_orders.append(order_data)

        except ImportError as error:

            rejected.append({
                "external_order_id": external_id,
                "rows": group["_row_number"].tolist(),
                "reason": str(error)
            })

    result = {
        "filename": file.filename,
        "channel": channel_code,
        "total_rows": len(df),
        "valid_orders": len(valid_orders),
        "rejected_orders": len(rejected),
        "duplicate_orders": len(duplicates),
        "errors": rejected,
        "duplicates": duplicates
    }

    if preview:

        result["preview"] = [
            {
                "external_order_id": order["external_order_id"],
                "order_date": order["order_date"].isoformat(),
                "gross_amount": float(order["gross_amount"]),
                "item_count": len(order["items"])
            }
            for order in valid_orders[:10]
        ]

        return result

    imported = 0

    try:

        for order_data in valid_orders:

            try:

                with db.session.begin_nested():

                    fields = {
                        key: value
                        for key, value in order_data.items()
                        if key != "items"
                    }

                    order = Order(
                        restaurant_id=user.restaurant_id,
                        channel_id=channel.id,
                        status="COMPLETED",
                        **fields
                    )

                    db.session.add(order)
                    db.session.flush()

                    for line in order_data["items"]:

                        db.session.add(
                            OrderItem(
                                order_id=order.id,
                                **line
                            )
                        )

                    db.session.flush()

                imported += 1

            except IntegrityError:

                duplicate = db.session.scalar(
                    db.select(Order.id).where(
                        Order.restaurant_id == user.restaurant_id,
                        Order.channel_id == channel.id,
                        Order.external_order_id ==
                        order_data["external_order_id"]
                    )
                )

                if duplicate is not None:

                    duplicates.append(
                        order_data["external_order_id"]
                    )

                else:

                    rejected.append({
                        "external_order_id":
                            order_data["external_order_id"],
                        "reason": "Database constraint violation"
                    })

        if rejected or duplicates:

            status = (
                "PARTIAL_SUCCESS"
                if imported else "NO_ORDERS_IMPORTED"
            )

        else:
            status = "COMPLETED"

        batch = ImportBatch(
            restaurant_id=user.restaurant_id,
            uploaded_by=user.id,
            filename=file.filename[:255],
            source=channel_code,
            status=status,
            total_rows=len(df),
            imported_orders=imported,
            rejected_orders=len(rejected),
            duplicate_orders=len(duplicates),
            errors={
                "rejected": rejected,
                "duplicates": duplicates
            }
        )

        db.session.add(batch)
        db.session.flush()

        result.update({
            "batch_id": batch.id,
            "status": status,
            "imported_orders": imported,
            "rejected_orders": len(rejected),
            "duplicate_orders": len(duplicates),
            "errors": rejected,
            "duplicates": duplicates
        })

        db.session.commit()

        return result

    except Exception:

        db.session.rollback()
        raise
