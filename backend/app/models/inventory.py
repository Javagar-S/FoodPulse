from sqlalchemy import func
from app.extensions import db


class Inventory(db.Model):

    __tablename__ = "inventory"

    id = db.Column(db.Integer, primary_key=True)

    ingredient_id = db.Column(
        db.Integer,
        db.ForeignKey("ingredients.id"),
        nullable=False,
        unique=True
    )

    current_stock = db.Column(
        db.Numeric(12, 4),
        nullable=False,
        default=0
    )

    reorder_level = db.Column(
        db.Numeric(12, 4),
        nullable=False,
        default=0
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    ingredient = db.relationship("Ingredient")

    __table_args__ = (
        db.CheckConstraint(
            "current_stock >= 0",
            name="ck_inventory_stock"
        ),
        db.CheckConstraint(
            "reorder_level >= 0",
            name="ck_inventory_reorder"
        ),
    )
