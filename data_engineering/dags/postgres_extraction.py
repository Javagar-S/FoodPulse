from datetime import datetime, timezone
from airflow.sdk import dag, task


@dag(
    dag_id="foodpulse_postgres_extraction",
    description="Extract and transform FoodPulse restaurant data",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["foodpulse", "postgres", "extraction"]
)
def foodpulse_postgres_extraction():

    @task(retries=2)
    def extract():

        from sqlalchemy import text
        from data_engineering.scripts.postgres_client import (
            get_postgres_engine
        )

        engine = get_postgres_engine()

        try:
            with engine.connect() as connection:

                result = connection.execute(
                    text("""
                        SELECT
                            COUNT(*) AS total_orders,
                            COALESCE(SUM(gross_amount), 0)
                                AS gross_sales,
                            COALESCE(SUM(discount_amount), 0)
                                AS discounts
                        FROM orders
                        WHERE status = 'COMPLETED'
                    """)
                ).mappings().one()

                data = {
                    "total_orders": result["total_orders"],
                    "gross_sales": str(result["gross_sales"]),
                    "discounts": str(result["discounts"])
                }

                print(f"Extracted data: {data}")

                return data

        finally:
            engine.dispose()

    @task
    def transform(data):

        from decimal import Decimal

        gross_sales = Decimal(data["gross_sales"])
        discounts = Decimal(data["discounts"])

        net_sales = gross_sales - discounts

        return {
            "total_orders": data["total_orders"],
            "gross_sales": str(gross_sales),
            "discounts": str(discounts),
            "net_sales": str(net_sales)
        }

    @task
    def load(data):

        print("=" * 45)
        print("FOODPULSE SALES EXTRACTION REPORT")
        print("=" * 45)

        print(f"Completed orders: {data['total_orders']}")
        print(f"Gross sales: INR {data['gross_sales']}")
        print(f"Discounts: INR {data['discounts']}")
        print(f"Net sales: INR {data['net_sales']}")

        print("=" * 45)
        print("Extraction completed successfully!")

    extracted_data = extract()
    transformed_data = transform(extracted_data)
    load(transformed_data)


foodpulse_postgres_extraction()