from sqlalchemy import func
from app.extensions import db


class ImportBatch(db.Model):

    __tablename__ = "import_batches"

    id = db.Column(db.Integer, primary_key=True)

    restaurant_id = db.Column(
        db.Integer,
        db.ForeignKey("restaurants.id"),
        nullable=False
    )

    uploaded_by = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    filename = db.Column(
        db.String(255),
        nullable=False
    )

    source = db.Column(
        db.String(30),
        nullable=False
    )

    status = db.Column(
        db.String(30),
        nullable=False,
        default="PROCESSING"
    )

    total_rows = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    imported_orders = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    rejected_orders = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    duplicate_orders = db.Column(
        db.Integer,
        nullable=False,
        default=0
    )

    errors = db.Column(db.JSON)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
