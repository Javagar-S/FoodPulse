
from datetime import datetime, timedelta, timezone

from airflow.sdk import dag, task

EXPECTED_TABLES = set(
    "categories ingredients inventory menu_items order_items orders recipe_items sales_channels stock_movements".split()
)


@dag(
    dag_id="foodpulse_etl_pipeline",
    description="FoodPulse Bronze, Silver and Gold ETL pipeline",
    start_date=datetime(
        2026, 12, 1,
        tzinfo=timezone.utc
    ),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    default_args={
        "owner": "foodpulse",
        "retries": 1,
        "retry_delay": timedelta(minutes=2)
    },
    tags=[
        "foodpulse",
        "postgres",
        "aws",
        "bronze",
        "silver",
        "gold"
    ]
)
def foodpulse_etl_pipeline():

    @task
    def extract_to_bronze():

        from data_engineering.scripts.export_postgres import (
            export_postgres
        )

        manifest = export_postgres()

        if not isinstance(manifest, dict):
            raise ValueError("Invalid extraction manifest")

        return manifest

    @task
    def verify_bronze(manifest):

        from data_engineering.scripts.s3_client import (
            get_s3_client,
            BUCKET_NAME
        )

        client = get_s3_client()

        tables = manifest["tables"]

        if set(tables) != EXPECTED_TABLES:
            raise ValueError("Unexpected or missing Bronze tables")

        prefixes = set()

        for name, metadata in tables.items():

            key = metadata["object_key"]
            prefixes.add(key.rsplit("/", 1)[0])

            response = client.head_object(
                Bucket=BUCKET_NAME,
                Key=key
            )

            if response["ContentLength"] <= 0:
                raise ValueError(f"Empty Bronze file: {name}")

            print(f"Bronze verified: {name}")

        if len(prefixes) != 1:
            raise ValueError("Files belong to different snapshots")

        expected_manifest_key = (
            f"{next(iter(prefixes))}/manifest.json"
        )

        manifest_key = manifest.get(
            "manifest_key",
            expected_manifest_key
        )

        if manifest_key != expected_manifest_key:
            raise ValueError("Incorrect manifest path")

        client.head_object(
            Bucket=BUCKET_NAME,
            Key=manifest_key
        )

        manifest["manifest_key"] = manifest_key
        manifest["total_tables"] = len(tables)

        manifest["total_rows"] = sum(
            m["rows"] for m in tables.values()
        )

        return manifest

    @task
    def transform_to_silver(manifest):

        from data_engineering.scripts.transform_data import (
            validate_and_transform
        )

        return validate_and_transform(manifest)

    @task
    def verify_silver(report):

        import io
        import pyarrow.parquet as pq

        from data_engineering.scripts.s3_client import (
            get_s3_client,
            BUCKET_NAME
        )

        client = get_s3_client()

        if set(report["tables"]) != EXPECTED_TABLES:
            raise ValueError("Unexpected or missing Silver tables")

        total_source = 0
        total_valid = 0
        total_rejected = 0

        for name, metadata in report["tables"].items():

            source = metadata["source_rows"]
            valid = metadata["valid_rows"]
            rejected = metadata["rejected_rows"]

            if source != valid + rejected:
                raise ValueError(
                    f"Row mismatch: {name}"
                )

            response = client.get_object(
                Bucket=BUCKET_NAME,
                Key=metadata["object_key"]
            )

            with response["Body"] as body:

                parquet = pq.ParquetFile(
                    io.BytesIO(body.read())
                )

                actual_rows = parquet.metadata.num_rows

            if actual_rows != valid:
                raise ValueError(
                    f"Parquet row mismatch: {name}"
                )

            if rejected:

                client.head_object(
                    Bucket=BUCKET_NAME,
                    Key=metadata["quarantine_key"]
                )

            total_source += source
            total_valid += valid
            total_rejected += rejected

            print(
                f"{name}: "
                f"verified={actual_rows}, "
                f"rejected={rejected}"
            )

        client.head_object(
            Bucket=BUCKET_NAME,
            Key=report["report_key"]
        )

        print("Silver verification completed")

        print(f"Source rows: {total_source}")
        print(f"Valid rows: {total_valid}")
        print(f"Rejected rows: {total_rejected}")

        return report

    # Warehouse Loading Task
    @task
    def load_to_warehouse(report):

        from data_engineering.scripts.load_warehouse import (
            load_warehouse
        )

        return load_warehouse(report)

    # Gold Layer Build Task
    @task
    def build_gold_layer(load_result):

        from data_engineering.scripts.build_gold import (
            build_gold
        )

        return build_gold(load_result)

    # Task Dependencies

    bronze_manifest = extract_to_bronze()

    verified_manifest = verify_bronze(
        bronze_manifest
    )

    silver_report = transform_to_silver(
        verified_manifest
    )

    verified_report = verify_silver(
        silver_report
    )

    warehouse_result = load_to_warehouse(
        verified_report
    )

    build_gold_layer(
        warehouse_result
    )


foodpulse_etl_pipeline()
