import os
import json
import tempfile

from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd

from sqlalchemy import text

from .postgres_client import get_postgres_engine
from .s3_client import upload_file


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


def export_postgres():

    engine = get_postgres_engine()

    bronze_prefix = os.getenv(
        "S3_BRONZE_PREFIX",
        "bronze"
    )

    now = datetime.now(timezone.utc)
    run_date = now.strftime("%Y-%m-%d")
    run_id = uuid4().hex

    base_prefix = (
        f"{bronze_prefix}/postgres/"
        f"date={run_date}/"
        f"run_id={run_id}"
    )

    manifest = {
        "run_id": run_id,
        "source": "postgresql",
        "extracted_at": now.isoformat(),
        "extraction_type": "full_snapshot",
        "tables": {}
    }

    try:

        with tempfile.TemporaryDirectory() as directory:

            local_dir = Path(directory)

            # STEP 1: Extract a consistent database snapshot.

            with engine.connect().execution_options(
                isolation_level="REPEATABLE READ"
            ) as connection:

                with connection.begin():

                    connection.execute(
                        text("SET TRANSACTION READ ONLY")
                    )

                    for table in TABLES:

                        print(f"\nExtracting {table}...")

                        local_file = (
                            local_dir / f"{table}.csv"
                        )

                        total_rows = 0
                        first_chunk = True

                        chunks = pd.read_sql_query(
                            text(
                                f"SELECT * FROM public.{table}"
                            ),
                            connection,
                            chunksize=10000,
                            coerce_float=False
                        )

                        for chunk in chunks:

                            chunk.to_csv(
                                local_file,
                                mode="w" if first_chunk else "a",
                                header=first_chunk,
                                index=False,
                                encoding="utf-8"
                            )

                            total_rows += len(chunk)
                            first_chunk = False

                        # Ensure empty tables have CSV headers.

                        if first_chunk:

                            empty_df = pd.read_sql_query(
                                text(
                                    f"SELECT * FROM public.{table} LIMIT 0"
                                ),
                                connection
                            )

                            empty_df.to_csv(
                                local_file,
                                index=False,
                                encoding="utf-8"
                            )

                        manifest["tables"][table] = {
                            "rows": total_rows
                        }

                        print(
                            f"{table}: {total_rows} rows"
                        )

            # STEP 2: Upload CSV files after closing
            # the database transaction.

            for table in TABLES:

                local_file = local_dir / f"{table}.csv"

                object_key = (
                    f"{base_prefix}/{table}.csv"
                )

                uri = upload_file(
                    local_file,
                    object_key
                )

                manifest["tables"][table].update({
                    "object_key": object_key,
                    "s3_uri": uri
                })

            # STEP 3: Generate complete manifest.

            manifest["total_tables"] = len(TABLES)

            manifest["total_rows"] = sum(
                item["rows"]
                for item in manifest["tables"].values()
            )

            manifest_key = (
                f"{base_prefix}/manifest.json"
            )

            manifest["manifest_key"] = manifest_key

            manifest_file = (
                local_dir / "manifest.json"
            )

            manifest_file.write_text(
                json.dumps(manifest, indent=2),
                encoding="utf-8"
            )

            # Upload manifest last.

            upload_file(
                manifest_file,
                manifest_key
            )

        print("\n" + "=" * 45)
        print("BRONZE EXTRACTION SUCCESSFUL")
        print("=" * 45)

        print(f"Run ID: {run_id}")
        print(f"Total tables: {manifest['total_tables']}")
        print(f"Total rows: {manifest['total_rows']}")
        print(f"Output prefix: {base_prefix}")
        print(f"Manifest key: {manifest_key}")

        return manifest

    finally:

        engine.dispose()


if __name__ == "__main__":
    export_postgres()