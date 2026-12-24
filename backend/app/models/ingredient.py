from sqlalchemy import func
from app.extensions import db


class Ingredient(db.Model):

    __tablename__ = "ingredients"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, unique=True)
    unit = db.Column(db.String(20), nullable=False)
    cost_per_unit = db.Column(db.Numeric(12, 4), nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    created_at = db.Column(
        db.DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "cost_per_unit >= 0",
            name="ck_ingredient_cost"
        ),
        db.CheckConstraint(
            "unit IN ('kg', 'litre', 'piece')",
            name="ck_ingredient_unit"
        ),
    )
