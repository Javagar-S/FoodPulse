from sqlalchemy import func
from app.extensions import db


class StockMovement(db.Model):

    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)

    ingredient_id = db.Column(
        db.Integer,
        db.ForeignKey("ingredients.id"),
        nullable=False,
        index=True
    )

    movement_type = db.Column(
        db.String(30),
        nullable=False
    )

    quantity = db.Column(
        db.Numeric(12, 4),
        nullable=False
    )

    unit_cost = db.Column(
        db.Numeric(12, 4),
        nullable=False
    )

    reference = db.Column(db.String(100))
    notes = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True
    )

    ingredient = db.relationship("Ingredient")

    __table_args__ = (
        db.CheckConstraint(
            "quantity > 0",
            name="ck_movement_quantity"
        ),
        db.CheckConstraint(
            "unit_cost >= 0",
            name="ck_movement_cost"
        ),
        db.CheckConstraint(
            "movement_type IN "
            "('PURCHASE', 'CONSUMPTION', 'WASTAGE', "
            "'ADJUSTMENT_IN', 'ADJUSTMENT_OUT')",
            name="ck_movement_type"
        ),
    )
