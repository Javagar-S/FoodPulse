from sqlalchemy import text

from .postgres_client import get_postgres_engine


def main():
    engine = get_postgres_engine()

    try:
        with engine.connect() as connection:

            database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            total_orders = connection.execute(
                text("SELECT COUNT(*) FROM orders")
            ).scalar()

            print("PostgreSQL connection successful!")
            print(f"Database: {database}")
            print(f"Total orders: {total_orders}")

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()