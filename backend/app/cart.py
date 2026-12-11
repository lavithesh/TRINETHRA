from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import joinedload

from .auth import authenticated
from .database import database
from .inventory import expire_reservations
from .models import CartItem, ProductSize, User
from .schemas import CartInput, Quantity

router = APIRouter(prefix="/cart")


def user_lock(db, user_id):
    db.execute(select(User.id).where(User.id == user_id).with_for_update()).scalar_one()


def cart_data(db, user_id):
    query = (select(CartItem).where(CartItem.user_id == user_id)
             .options(joinedload(CartItem.variant).joinedload(ProductSize.product))
             .order_by(CartItem.id))
    rows = db.scalars(query)
    return [{"id": row.id, "product_id": row.variant.product_id, "name": row.variant.product.name,
             "image_url": row.variant.product.image_url, "size": row.variant.size,
             "stock": row.variant.stock if row.variant.is_active and row.variant.product.is_active else 0,
             "price": row.variant.product.selling_price, "quantity": row.quantity} for row in rows]


def save_cart(db, user_id):
    items = cart_data(db, user_id)
    db.commit()
    return items


def check_stock(variant, quantity):
    if not variant or not variant.is_active or not variant.product.is_active or variant.stock < quantity:
        raise HTTPException(409, "That size is unavailable in the selected quantity.")


def find_item(db, user_id, item_id):
    item = db.scalar(select(CartItem).where(CartItem.user_id == user_id, CartItem.id == item_id))
    if not item:
        raise HTTPException(404, "Bag item not found.")
    return item


@router.get("")
def cart(user=Depends(authenticated), db=Depends(database)):
    return cart_data(db, user.id)


@router.post("")
def add(data: CartInput, user=Depends(authenticated), db=Depends(database)):
    expire_reservations(db)
    user_lock(db, user.id)
    item = db.scalar(select(CartItem).where(CartItem.user_id == user.id,
                                          CartItem.product_size_id == data.product_size_id))
    quantity = data.quantity + (item.quantity if item else 0)
    if quantity > 20:
        raise HTTPException(422, "Maximum 20 units of each size per order.")
    check_stock(db.get(ProductSize, data.product_size_id), quantity)
    if item:
        item.quantity = quantity
    else:
        db.add(CartItem(user_id=user.id, product_size_id=data.product_size_id, quantity=quantity))
    return save_cart(db, user.id)


@router.delete("/clear")
def clear(user=Depends(authenticated), db=Depends(database)):
    user_lock(db, user.id)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return []


@router.put("/{item_id}")
def change(item_id: int, data: Quantity, user=Depends(authenticated), db=Depends(database)):
    expire_reservations(db)
    user_lock(db, user.id)
    item = find_item(db, user.id, item_id)
    if data.quantity > item.quantity:
        check_stock(item.variant, data.quantity)
    item.quantity = data.quantity
    return save_cart(db, user.id)


@router.delete("/{item_id}")
def remove(item_id: int, user=Depends(authenticated), db=Depends(database)):
    user_lock(db, user.id)
    db.delete(find_item(db, user.id, item_id))
    return save_cart(db, user.id)

