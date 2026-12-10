import argparse
from decimal import Decimal

import bcrypt
from sqlalchemy import select

from .database import Session, settings
from .models import Product, ProductSize, User

SAMPLES = [
    ("Sage Meadow Dress", "Dresses", "sage", 1599, 1999,
     "A flowing floral dress in soft sage, with an easy fit for slow mornings and weekend plans."),
    ("Gulabi Festive Lehenga", "Festive Wear", "rose", 3899, 4699,
     "Dusty rose embroidery and a sweeping skirt make this set a graceful choice for celebrations."),
    ("Kanchana Silk Saree", "Sarees", "gold", 2499, 2999,
     "A golden drape with a lustrous finish and a classic woven border."),
    ("Garnet Anarkali", "Festive Wear", "wine", 2899, 3499,
     "A deep garnet Anarkali with delicate gold detailing and a matching dupatta."),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", action="store_true")
    args = parser.parse_args()
    with Session() as db:
        if settings.admin_email or settings.admin_password:
            if not settings.admin_email or not 12 <= len(settings.admin_password.encode()) <= 72:
                raise SystemExit("Set ADMIN_EMAIL and an ADMIN_PASSWORD of 12–72 UTF-8 bytes.")
            email = settings.admin_email.lower()
            account = db.scalar(select(User).where(User.email == email))
            if account and account.role != "ADMIN":
                raise SystemExit("ADMIN_EMAIL is already in use by a customer.")
            if not account:
                account = User(name="Store Admin", email=email, phone="", role="ADMIN")
                db.add(account)
            account.password_hash = bcrypt.hashpw(settings.admin_password.encode(), bcrypt.gensalt()).decode()
        if args.samples:
            for name, category, image, price, original, description in SAMPLES:
                if not db.scalar(select(Product.id).where(Product.name == name)):
                    sizes = ["Free Size"] if category == "Sarees" else ["S", "M", "L", "XL"]
                    db.add(Product(name=name, category=category, description=description,
                                   image_url=f"/catalog/{image}.webp", selling_price=Decimal(price),
                                   original_price=Decimal(original),
                                   sizes=[ProductSize(size=size, stock=6) for size in sizes]))
        db.commit()
    print("Seed complete.")


if __name__ == "__main__":
    main()

