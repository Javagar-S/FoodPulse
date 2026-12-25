import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


WAREHOUSE_DATABASE = "foodpulse_warehouse"


def get_warehouse_engine():

    database_url = os.getenv("WAREHOUSE_DATABASE_URL")

    if not database_url:

        operational_url = os.environ["DATABASE_URL"]

        database_url = make_url(
            operational_url
        ).set(
            database=WAREHOUSE_DATABASE
        )

    url = make_url(database_url)

    if url.database != WAREHOUSE_DATABASE:

        raise ValueError(
            "Incorrect warehouse database configuration"
        )

    return create_engine(
        url,
        pool_pre_ping=True
    )


def test_warehouse_connection():

    engine = get_warehouse_engine()

    try:

        with engine.connect() as connection:

            database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            if database != WAREHOUSE_DATABASE:
                raise RuntimeError("Incorrect database")

            schemas = connection.execute(
                text("""
                    SELECT schema_name
                    FROM information_schema.schemata
                    WHERE schema_name IN (
                        'staging',
                        'core',
                        'analytics',
                        'audit'
                    )
                    ORDER BY schema_name
                """)
            ).scalars().all()

            expected = {
                "staging",
                "core",
                "analytics",
                "audit"
            }

            if set(schemas) != expected:
                raise RuntimeError(
                    f"Missing schemas: {expected - set(schemas)}"
                )

            print("Warehouse connection successful!")
            print(f"Database: {database}")
            print(f"Schemas: {schemas}")

    finally:

        engine.dispose()


if __name__ == "__main__":
    test_warehouse_connection()