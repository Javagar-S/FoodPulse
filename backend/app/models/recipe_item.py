from app.extensions import db


class RecipeItem(db.Model):

    __tablename__ = "recipe_items"

    id = db.Column(db.Integer, primary_key=True)

    menu_item_id = db.Column(
        db.Integer,
        db.ForeignKey("menu_items.id"),
        nullable=False
    )

    ingredient_id = db.Column(
        db.Integer,
        db.ForeignKey("ingredients.id"),
        nullable=False
    )

    quantity = db.Column(
        db.Numeric(12, 4),
        nullable=False
    )

    menu_item = db.relationship("MenuItem")
    ingredient = db.relationship("Ingredient")

    __table_args__ = (
        db.UniqueConstraint(
            "menu_item_id",
            "ingredient_id",
            name="uq_recipe_ingredient"
        ),
        db.CheckConstraint(
            "quantity > 0",
            name="ck_recipe_quantity"
        ),
    )
