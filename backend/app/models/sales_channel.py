from app.extensions import db


class SalesChannel(db.Model):

    __tablename__ = "sales_channels"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, unique=True)
    code = db.Column(db.String(30), nullable=False, unique=True)

    commission_rate = db.Column(
        db.Numeric(5, 2),
        nullable=False,
        default=0
    )

    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True
    )

    __table_args__ = (
        db.CheckConstraint(
            "commission_rate >= 0 AND commission_rate <= 100",
            name="ck_channel_commission"
        ),
    )
