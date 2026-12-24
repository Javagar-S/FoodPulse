import os
import json
import tempfile

from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

import pandas as pd

from sqlalchemy import create_engine, text
from dotenv import load_dotenv

from .s3_client import upload_file


ROOT_DIR = Path(__file__).resolve().parents[2]

load_dotenv(ROOT_DIR / ".env")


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

    database_url = os.environ["DATABASE_URL"]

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

    engine = create_engine(
        database_url,
        pool_pre_ping=True
    )

    manifest = {
        "run_id": run_id,
        "extracted_at": now.isoformat(),
        "tables": {}
    }

    try:

        with tempfile.TemporaryDirectory() as directory:

            local_dir = Path(directory)

            # Use a consistent database snapshot.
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
                                f"SELECT * FROM {table}"
                            ),
                            connection,
                            chunksize=10000,
                            coerce_float=False
                        )

                        for chunk in chunks:

                            chunk.to_csv(
                                local_file,
                                mode=(
                                    "w"
                                    if first_chunk
                                    else "a"
                                ),
                                header=first_chunk,
                                index=False,
                                encoding="utf-8"
                            )

                            total_rows += len(chunk)

                            first_chunk = False

                        object_key = (
                            f"{base_prefix}/{table}.csv"
                        )

                        print(
                            f"Extracted rows: {total_rows}"
                        )

                        uri = upload_file(
                            local_file,
                            object_key
                        )

                        manifest["tables"][table] = {
                            "rows": total_rows,
                            "object_key": object_key,
                            "s3_uri": uri
                        }

            manifest_file = (
                local_dir / "manifest.json"
            )

            manifest_file.write_text(
                json.dumps(manifest, indent=2),
                encoding="utf-8"
            )

            # Upload manifest last.
            # Its existence marks a completed extraction.

            upload_file(
                manifest_file,
                f"{base_prefix}/manifest.json"
            )

        print("\nExport completed successfully!")

        print(f"Run ID: {run_id}")

        print(f"Output prefix: {base_prefix}")

        return manifest

    finally:

        engine.dispose()


if __name__ == "__main__":
    export_postgres()

