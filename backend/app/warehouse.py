import os

from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine


ROOT_DIR = Path(__file__).resolve().parents[2]

load_dotenv(ROOT_DIR / ".env")


warehouse_url = os.getenv("WAREHOUSE_DATABASE_URL")

if not warehouse_url:
    raise RuntimeError(
        "WAREHOUSE_DATABASE_URL is not configured"
    )


warehouse_engine = create_engine(
    warehouse_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args={
        "connect_timeout": 5,
        "options": "-c default_transaction_read_only=on"
    }
)