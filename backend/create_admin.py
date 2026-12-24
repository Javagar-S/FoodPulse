from getpass import getpass

from app import create_app
from app.extensions import db
from app.models import Restaurant, User


app = create_app()


def create_admin():

    restaurant = db.session.execute(
        db.select(Restaurant)
    ).scalars().first()

    if restaurant is None:
        print("Run seed.py before creating the owner.")
        return

    name = input("Full name: ").strip()
    email = input("Email: ").strip().lower()

    if not name or "@" not in email:
        print("Enter a valid name and email.")
        return

    existing_user = db.session.execute(
        db.select(User).where(User.email == email)
    ).scalar_one_or_none()

    if existing_user:
        print("A user with this email already exists.")
        return

    password = getpass("Password: ")
    confirm = getpass("Confirm password: ")

    if len(password) < 12:
        print("Password must contain at least 12 characters.")
        return

    if password != confirm:
        print("Passwords do not match.")
        return

    user = User(
        restaurant_id=restaurant.id,
        full_name=name,
        email=email,
        role="OWNER"
    )

    user.set_password(password)

    try:
        db.session.add(user)
        db.session.commit()

        print("Owner account created successfully!")
        print(f"Email: {user.email}")
        print(f"Role: {user.role}")

    except Exception:
        db.session.rollback()
        raise


if __name__ == "__main__":

    with app.app_context():
        create_admin()
