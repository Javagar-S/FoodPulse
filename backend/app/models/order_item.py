from app.extensions import db


class OrderItem(db.Model):

    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id"),
        nullable=False,
        index=True
    )

    menu_item_id = db.Column(
        db.Integer,
        db.ForeignKey("menu_items.id"),
        nullable=False,
        index=True
    )

    quantity = db.Column(
        db.Integer,
        nullable=False
    )

    unit_price = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    unit_food_cost = db.Column(
        db.Numeric(12, 4),
        nullable=False
    )

    order = db.relationship(
        "Order",
        back_populates="items"
    )

    menu_item = db.relationship("MenuItem")

    @property
    def total_price(self):
        return self.quantity * self.unit_price

    @property
    def total_food_cost(self):
        return self.quantity * self.unit_food_cost

    __table_args__ = (
        db.CheckConstraint(
            "quantity > 0",
            name="ck_order_item_quantity"
        ),

        db.CheckConstraint(
            "unit_price >= 0",
            name="ck_order_item_price"
        ),

        db.CheckConstraint(
            "unit_food_cost >= 0",
            name="ck_order_item_food_cost"
        ),
    )
