
import io

import pyarrow.parquet as pq

from sqlalchemy import text, MetaData, Table

from .s3_client import get_s3_client, BUCKET_NAME
from .warehouse_client import get_warehouse_engine


TABLES = [
    "categories",
    "menu_items",
    "ingredients",
    "recipe_items",
    "inventory",
    "stock_movements",
    "sales_channels",
    "orders",
    "order_items"
]


def load_warehouse(report):

    client = get_s3_client()
    engine = get_warehouse_engine()

    run_id = report["run_id"]

    loaded_tables = {}
    datasets = {}

    try:

        if set(report["tables"]) != set(TABLES):
            raise ValueError("Incomplete Silver snapshot")

        # Read Silver Parquet files from S3.
        for name in TABLES:

            metadata = report["tables"][name]

            response = client.get_object(
                Bucket=BUCKET_NAME,
                Key=metadata["object_key"]
            )

            with response["Body"] as body:

                dataset = pq.read_table(
                    io.BytesIO(body.read())
                )

            if dataset.num_rows != metadata["valid_rows"]:
                raise ValueError(
                    f"Silver row count mismatch: {name}"
                )

            datasets[name] = dataset

            print(f"Downloaded: {name}")

        # Load the complete snapshot in one transaction.
        with engine.begin() as connection:

            database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            if database != "foodpulse_warehouse":
                raise RuntimeError(
                    "Incorrect target database"
                )

            db_metadata = MetaData()
            staging_tables = {}

            # Validate table structures.
            for name in TABLES:

                target = Table(
                    name,
                    db_metadata,
                    schema="staging",
                    autoload_with=connection
                )

                source_columns = set(
                    datasets[name].column_names
                )

                target_columns = set(
                    target.columns.keys()
                )

                if source_columns != target_columns:

                    raise ValueError(
                        f"Column mismatch: {name}. "
                        f"Missing: "
                        f"{target_columns - source_columns}. "
                        f"Unexpected: "
                        f"{source_columns - target_columns}"
                    )

                staging_tables[name] = target

            # Remove the previous staging snapshot.
            for name in TABLES:

                connection.execute(
                    text(f"TRUNCATE TABLE staging.{name}")
                )

            # Insert the new snapshot.
            for name in TABLES:

                target = staging_tables[name]

                for batch in datasets[name].to_batches(
                    max_chunksize=1000
                ):

                    records = batch.to_pylist()

                    if records:

                        connection.execute(
                            target.insert(),
                            records
                        )

                actual_count = connection.execute(
                    text(f"SELECT COUNT(*) FROM staging.{name}")
                ).scalar()

                expected_count = report["tables"][
                    name
                ]["valid_rows"]

                if actual_count != expected_count:
                    raise ValueError(
                        f"Warehouse row count mismatch: {name}"
                    )

                loaded_tables[name] = actual_count

                print(
                    f"Loaded {name}: "
                    f"{actual_count} rows"
                )

            # Record loading information.
            connection.execute(
                text("""
                    INSERT INTO audit.etl_run_log (
                        run_id,
                        status,
                        source_rows,
                        valid_rows,
                        rejected_rows,
                        extracted_at,
                        loaded_at
                    )
                    VALUES (
                        :run_id,
                        'STAGING_LOADED',
                        :source_rows,
                        :valid_rows,
                        :rejected_rows,
                        :extracted_at,
                        CURRENT_TIMESTAMP
                    )
                    ON CONFLICT (run_id)
                    DO UPDATE SET
                        status = EXCLUDED.status,
                        source_rows = EXCLUDED.source_rows,
                        valid_rows = EXCLUDED.valid_rows,
                        rejected_rows = EXCLUDED.rejected_rows,
                        loaded_at = EXCLUDED.loaded_at,
                        error_message = NULL
                """),
                {
                    "run_id": run_id,
                    "source_rows": sum(
                        m["source_rows"]
                        for m in report["tables"].values()
                    ),
                    "valid_rows": sum(
                        m["valid_rows"]
                        for m in report["tables"].values()
                    ),
                    "rejected_rows": sum(
                        m["rejected_rows"]
                        for m in report["tables"].values()
                    ),
                    "extracted_at": report["extracted_at"]
                }
            )

        print("Warehouse staging load successful!")

        return {
            "run_id": run_id,
            "status": "STAGING_LOADED",
            "tables": loaded_tables,
            "total_rows": sum(loaded_tables.values())
        }

    finally:

        engine.dispose()
