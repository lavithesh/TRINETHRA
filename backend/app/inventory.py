from fastapi import HTTPException
from sqlalchemy import select

from .database import now
from .models import Order, OrderItem, Product, ProductSize

CATEGORIES = ["Dresses", "Sarees", "Festive Wear"]


def product_data(product, include_inactive=False):
    return {
        "id": product.id, "name": product.name, "description": product.description,
        "category": product.category, "original_price": product.original_price,
        "selling_price": product.selling_price, "image_url": product.image_url,
        "is_active": product.is_active,
        "sizes": [{"id": v.id, "size": v.size, "stock": v.stock}
                  for v in product.sizes if v.is_active or include_inactive],
    }


def locked_variants(db, ids):
    return {v.id: v for v in db.scalars(select(ProductSize).where(
        ProductSize.id.in_(set(ids)),
    ).order_by(ProductSize.id).with_for_update().execution_options(populate_existing=True))}


def expire_reservations(db):
    # Lock each order before its sizes, the same order used by payment reconciliation.
    ids = db.scalars(select(Order.id).where(Order.payment_status == "PENDING", Order.expires_at <= now())
                     .order_by(Order.id).limit(100)).all()
    if not ids:
        return
    db.commit()
    for order_id in ids:
        order = db.scalar(select(Order).where(Order.id == order_id).with_for_update()
                          .execution_options(populate_existing=True))
        if order.payment_status == "PENDING" and order.expires_at <= now():
            variants = locked_variants(db, [item.product_size_id for item in order.items])
            for item in order.items:
                variants[item.product_size_id].stock += item.quantity
            order.payment_status = "EXPIRED"
            order.order_status = "CANCELLED"
            order.status_updated_at = now()
        db.commit()


def reserve(db, selections):
    snapshots = []
    variants = locked_variants(db, selections)
    for variant_id, quantity in selections.items():
        variant = variants.get(variant_id)
        if not variant or not variant.is_active or not variant.product.is_active or variant.stock < quantity:
            raise HTTPException(409, "A selected size is no longer available in that quantity.")
        variant.stock -= quantity
        product = variant.product
        snapshots.append(OrderItem(product_id=product.id, product_size_id=variant.id,
                                   product_name=product.name, product_image_url=product.image_url,
                                   size=variant.size, quantity=quantity, price=product.selling_price))
    return snapshots

