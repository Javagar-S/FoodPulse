
from pathlib import Path

from sqlalchemy import text

from .warehouse_client import get_warehouse_engine


SQL_FILE = (
    Path(__file__).resolve().parents[1]
    / "sql"
    / "04_build_gold.sql"
)


TABLE_MAPPING = {
    "dim_channel": "sales_channels",
    "dim_menu_item": "menu_items",
    "dim_ingredient": "ingredients",
    "fact_orders": "orders",
    "fact_order_items": "order_items",
    "fact_inventory": "inventory",
    "fact_stock_movements": "stock_movements"
}


def build_gold(load_result=None):

    engine = get_warehouse_engine()

    try:

        with engine.begin() as connection:

            # 1. Verify target database.
            database = connection.execute(
                text("SELECT current_database()")
            ).scalar()

            if database != "foodpulse_warehouse":
                raise RuntimeError(
                    "Incorrect target database"
                )

            # 2. Prevent staging replacement during Gold build.
            connection.execute(text("""
                LOCK TABLE
                    staging.categories,
                    staging.menu_items,
                    staging.ingredients,
                    staging.recipe_items,
                    staging.inventory,
                    staging.stock_movements,
                    staging.sales_channels,
                    staging.orders,
                    staging.order_items
                IN SHARE MODE
            """))

            # 3. Identify the latest staging snapshot.
            # Fixed: use run_id instead of nonexistent id.
            audit = connection.execute(
                text("""
                    SELECT
                        run_id,
                        rejected_rows
                    FROM audit.etl_run_log
                    WHERE status IN (
                        'STAGING_LOADED',
                        'SUCCESS'
                    )
                    ORDER BY
                        loaded_at DESC,
                        run_id DESC
                    LIMIT 1
                """)
            ).mappings().first()

            if not audit:
                raise ValueError(
                    "No staging snapshot found"
                )

            run_id = audit["run_id"]

            # 4. Validate snapshot consistency.
            if load_result:

                if load_result["run_id"] != run_id:
                    raise ValueError(
                        "Snapshot run ID mismatch"
                    )

            # 5. Reject incomplete or invalid snapshots.
            if audit["rejected_rows"] != 0:
                raise ValueError(
                    "Review quarantined records before "
                    "publishing financial analytics"
                )

            # 6. Validate order and item revenue consistency.
            mismatches = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM staging.orders o
                    LEFT JOIN (
                        SELECT
                            order_id,
                            SUM(quantity * unit_price) AS total
                        FROM staging.order_items
                        GROUP BY order_id
                    ) i
                        ON o.id = i.order_id
                    WHERE ABS(
                        o.gross_amount
                        - COALESCE(i.total, 0)
                    ) > 0.01
                """)
            ).scalar()

            if mismatches:
                raise ValueError(
                    f"{mismatches} inconsistent order totals"
                )

            # 7. Execute Gold SQL transformations.
            if not SQL_FILE.exists():
                raise FileNotFoundError(
                    f"Gold SQL file not found: {SQL_FILE}"
                )

            sql = SQL_FILE.read_text(
                encoding="utf-8"
            )

            for statement in sql.split(";"):

                if statement.strip():

                    connection.exec_driver_sql(
                        statement
                    )

            # 8. Validate Gold table row counts.
            counts = {}

            for target, source in TABLE_MAPPING.items():

                expected = connection.execute(
                    text(
                        f"SELECT COUNT(*) "
                        f"FROM staging.{source}"
                    )
                ).scalar()

                actual = connection.execute(
                    text(
                        f"SELECT COUNT(*) "
                        f"FROM core.{target}"
                    )
                ).scalar()

                if expected != actual:
                    raise ValueError(
                        f"Row count mismatch: {target}. "
                        f"Expected {expected}, got {actual}"
                    )

                counts[target] = actual

                print(
                    f"{target}: {actual} rows"
                )

            # 9. Reconcile order and item contribution profit.
            profit_mismatches = connection.execute(
                text("""
                    SELECT COUNT(*)
                    FROM core.fact_orders o
                    LEFT JOIN (
                        SELECT
                            order_id,
                            SUM(contribution_profit) AS profit
                        FROM core.fact_order_items
                        GROUP BY order_id
                    ) i
                        ON o.order_id = i.order_id
                    WHERE ABS(
                        o.contribution_profit
                        - COALESCE(i.profit, 0)
                    ) > 0.01
                """)
            ).scalar()

            if profit_mismatches:
                raise ValueError(
                    "Profit reconciliation failed"
                )

            # 10. Update pipeline audit information.
            connection.execute(
                text("""
                    UPDATE audit.etl_run_log
                    SET
                        status = 'SUCCESS',
                        loaded_at = CURRENT_TIMESTAMP,
                        error_message = NULL
                    WHERE run_id = :run_id
                """),
                {
                    "run_id": run_id
                }
            )

        # Transaction committed successfully.
        print("Gold layer successfully built!")

        total_rows = sum(counts.values())

        print(f"ETL Run ID: {run_id}")
        print(f"Gold tables: {len(counts)}")
        print(f"Total Gold rows: {total_rows}")

        return {
            "run_id": run_id,
            "status": "SUCCESS",
            "tables": counts,
            "total_rows": total_rows
        }

    finally:

        engine.dispose()


if __name__ == "__main__":

    result = build_gold()

    print("\nGold Layer Build Result")
    print("=======================")
    print(f"Run ID: {result['run_id']}")
    print(f"Status: {result['status']}")
    print(f"Total Rows: {result['total_rows']}")

    for table, count in result["tables"].items():
        print(f"{table}: {count}")
