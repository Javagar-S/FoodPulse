from sqlalchemy import func
from app.extensions import db


class Order(db.Model):

    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)

    restaurant_id = db.Column(
        db.Integer,
        db.ForeignKey("restaurants.id"),
        nullable=False
    )

    channel_id = db.Column(
        db.Integer,
        db.ForeignKey("sales_channels.id"),
        nullable=False,
        index=True
    )

    external_order_id = db.Column(
        db.String(100),
        nullable=False
    )

    order_type = db.Column(
        db.String(20),
        nullable=False
    )

    order_date = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        index=True
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="COMPLETED"
    )

    gross_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    discount_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=0
    )

    tax_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=0
    )

    commission_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=0
    )

    packaging_cost = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=0
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    restaurant = db.relationship("Restaurant")
    channel = db.relationship("SalesChannel")

    items = db.relationship(
        "OrderItem",
        back_populates="order",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.UniqueConstraint(
            "restaurant_id",
            "channel_id",
            "external_order_id",
            name="uq_external_order"
        ),

        db.CheckConstraint(
            "order_type IN "
            "('DINE_IN', 'TAKEAWAY', 'DELIVERY')",
            name="ck_order_type"
        ),

        db.CheckConstraint(
            "status IN "
            "('PENDING', 'COMPLETED', 'CANCELLED', 'REFUNDED')",
            name="ck_order_status"
        ),

        db.CheckConstraint(
            "gross_amount >= 0 AND "
            "discount_amount >= 0 AND "
            "discount_amount <= gross_amount AND "
            "tax_amount >= 0 AND "
            "commission_amount >= 0 AND "
            "packaging_cost >= 0",
            name="ck_order_amounts"
        ),
    )
