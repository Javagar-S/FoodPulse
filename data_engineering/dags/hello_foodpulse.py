
from datetime import datetime, timezone

from airflow.sdk import dag, task


@dag(
    dag_id="hello_foodpulse",
    description="My first FoodPulse Airflow pipeline",
    start_date=datetime(
        2026, 12, 1,
        tzinfo=timezone.utc
    ),
    schedule=None,
    catchup=False,
    tags=["foodpulse", "learning"]
)
def hello_foodpulse():

    @task
    def extract():

        print("Extracting restaurant sales data")

        sales = [100, 200, 300, 400, 500]

        return sales

    @task
    def transform(sales):

        print("Transforming restaurant sales data")

        total_sales = sum(sales)

        return total_sales

    @task
    def load(total_sales):

        print("Loading processed data")

        print(f"Total restaurant sales: INR {total_sales}")

    sales_data = extract()

    processed_data = transform(sales_data)

    load(processed_data)


hello_foodpulse()
