import hashlib
import hmac
import json
from datetime import timedelta

import razorpay
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .auth import authenticated
from .cart import user_lock
from .database import Session, database, now, settings
from .inventory import expire_reservations, locked_variants, reserve
from .models import CartItem, Order
from .order_messages import add_message, messages_for
from .schemas import Checkout, OrderMessageInput, VerifyPayment

router = APIRouter()
INDIA_OFFSET = timedelta(hours=5, minutes=30)
ADDRESS_FIELDS = ("customer_name", "phone", "house_number", "street_address", "landmark",
                  "city", "district", "state", "pincode")


def order_data(order):
    fields = ("id", *ADDRESS_FIELDS, "total_amount", "delivery_charge", "payment_status",
              "order_status", "razorpay_payment_id", "created_at", "expires_at")
    # Base the reference on the saved creation date so it stays the same through every status.
    local_created = order.created_at + INDIA_OFFSET
    estimate = None
    if order.payment_status == "PAID" and order.order_status in {"PLACED", "PROCESSING", "SHIPPED"}:
        placed = order.placed_at or order.created_at
        placed_date = (placed + INDIA_OFFSET).date()
        estimate = {"from": placed_date + timedelta(days=4), "to": placed_date + timedelta(days=5)}
    return {**{key: getattr(order, key) for key in fields},
            "reference": f"TRI-{local_created:%y}-{order.id:05d}",
            "estimated_delivery": estimate,
            "status_updated_at": order.status_updated_at.isoformat() + "Z" if order.status_updated_at else None,
            "items": [{key: getattr(item, key) for key in (
                "id", "product_id", "product_name", "product_image_url", "size", "quantity", "price",
            )} for item in order.items]}


def owned_order(db, user_id, order_id):
    order = db.scalar(select(Order).where(Order.user_id == user_id, Order.id == order_id))
    if not order:
        raise HTTPException(404, "Order not found.")
    return order


def gateway():
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(503, "Online payments are currently unavailable.")
    return razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))


def gateway_request(method, *args, **kwargs):
    try:
        return method(*args, **kwargs)
    except Exception as exc:
        raise HTTPException(502, "Razorpay is temporarily unavailable. Try again shortly.") from exc


def create_local_order(data, user, db):
    user_id = user.id
    expire_reservations(db)
    user_lock(db, user_id)
    key = str(data.checkout_key)
    order = db.scalar(select(Order).where(Order.user_id == user_id, Order.checkout_key == key))
    if order:
        return order
    if data.item:
        selections = {data.item.product_size_id: data.item.quantity}
    else:
        selections = dict(db.execute(select(CartItem.product_size_id, CartItem.quantity)
                                     .where(CartItem.user_id == user_id)).all())
    if not selections:
        raise HTTPException(400, "Your shopping bag is empty.")
    items = reserve(db, selections)
    delivery = settings.delivery_charge
    total = sum(item.price * item.quantity for item in items) + delivery
    if not 1 <= total <= 99999999:
        raise HTTPException(400, "Order total is outside the accepted range.")
    address = data.model_dump(include=set(ADDRESS_FIELDS))
    order = Order(user_id=user_id, checkout_key=key, **address, items=items, total_amount=total,
                  delivery_charge=delivery, expires_at=now()+timedelta(minutes=20),
                  from_cart=data.item is None)
    db.add(order)
    db.flush()
    return order


@router.post("/orders", status_code=201)
def create_order(data: Checkout, user=Depends(authenticated), db=Depends(database)):
    gateway()
    order = create_local_order(data, user, db)
    db.commit()
    return order_data(order)


@router.get("/orders/my-orders")
def my_orders(user=Depends(authenticated), db=Depends(database)):
    expire_reservations(db)
    query = (select(Order).where(Order.user_id == user.id)
             .options(selectinload(Order.items)).order_by(Order.id.desc()))
    return [order_data(order) for order in db.scalars(query)]


@router.get("/orders/{order_id}")
def get_order(order_id: int, user=Depends(authenticated), db=Depends(database)):
    expire_reservations(db)
    return order_data(owned_order(db, user.id, order_id))


@router.get("/orders/{order_id}/messages")
def order_messages(order_id: int, user=Depends(authenticated), db=Depends(database)):
    owned_order(db, user.id, order_id)
    return messages_for(db, order_id)


@router.post("/orders/{order_id}/messages", status_code=201)
def send_order_message(order_id: int, data: OrderMessageInput, user=Depends(authenticated), db=Depends(database)):
    owned_order(db, user.id, order_id)
    return add_message(db, order_id, "USER", data.body)


@router.post("/payment/create-order")
def payment_order(data: Checkout, user=Depends(authenticated), db=Depends(database)):
    client = gateway()
    order = create_local_order(data, user, db)
    return payment_session(db, order, client)


def payment_session(db, order, client):
    order_id = order.id
    db.commit()
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update()
                      .execution_options(populate_existing=True))
    if order.payment_status in {"PAID", "REVIEW"}:
        return {"order_id": order.id, "payment_status": order.payment_status}
    if order.payment_status != "PENDING" or order.expires_at <= now():
        raise HTTPException(409, "This reservation expired. Start a new checkout.")
    if not order.razorpay_order_id:
        external = gateway_request(client.order.create, {
            "amount": int(order.total_amount * 100), "currency": "INR",
            "receipt": f"trinethra-{order.id}", "partial_payment": False,
            "notes": {"trinethra_order_id": str(order.id)},
        })
        order.razorpay_order_id = external["id"]
    db.commit()
    return {"order_id": order.id, "razorpay_order_id": order.razorpay_order_id,
            "amount": int(order.total_amount * 100), "currency": "INR",
            "key": settings.razorpay_key_id, "expires_at": order.expires_at.isoformat()+"Z"}


@router.post("/payment/orders/{order_id}/resume")
def resume_payment(order_id: int, user=Depends(authenticated), db=Depends(database)):
    order = owned_order(db, user.id, order_id)
    if order.payment_status in {"PAID", "REVIEW"}:
        return {"order_id": order.id, "payment_status": order.payment_status}
    client = gateway()
    if order.razorpay_order_id:
        payments = gateway_request(client.order.payments, order.razorpay_order_id)["items"]
        captured = next((item for item in payments if item["status"] == "captured"), None)
        if captured:
            settled = reconcile(db, captured, user.id)
            return {"order_id": settled.id, "payment_status": settled.payment_status}
        if any(item["status"] == "authorized" for item in payments):
            raise HTTPException(409, "Payment is awaiting capture. Check this order again shortly.")
    expire_reservations(db)
    return payment_session(db, order, client)


def reconcile(db, payment, user_id=None):
    reference = payment.get("order_id")
    ownership = select(Order).where(Order.razorpay_order_id == reference)
    if user_id is not None:
        ownership = ownership.where(Order.user_id == user_id)
    if user_id is None and reference:
        user_id = db.scalar(select(Order.user_id).where(Order.razorpay_order_id == reference))
    if not reference or user_id is None:
        raise HTTPException(404, "Payment order not found.")
    user_lock(db, user_id)
    order = db.scalar(ownership.with_for_update().execution_options(populate_existing=True))
    if not order:
        raise HTTPException(404, "Payment order not found.")
    if (payment.get("status") != "captured" or payment.get("currency") != "INR"
            or payment.get("amount") != int(order.total_amount * 100) or not payment.get("id")):
        raise HTTPException(409, "Payment capture has not been confirmed.")
    if order.payment_status in {"PAID", "REVIEW"}:
        if order.razorpay_payment_id != payment["id"]:
            raise HTTPException(409, "A different payment already settled this order.")
        return order
    order.razorpay_payment_id = payment["id"]
    if order.payment_status == "EXPIRED":
        variants = locked_variants(db, [item.product_size_id for item in order.items])
        if any(variants[item.product_size_id].stock < item.quantity
               or not variants[item.product_size_id].is_active
               or not variants[item.product_size_id].product.is_active for item in order.items):
            order.payment_status = "REVIEW"
            db.commit()
            return order
        for item in order.items:
            variants[item.product_size_id].stock -= item.quantity
    order.payment_status = "PAID"
    order.order_status = "PLACED"
    order.placed_at = order.status_updated_at = now()
    if order.from_cart:
        for item in order.items:
            row = db.scalar(select(CartItem).where(CartItem.user_id == order.user_id,
                                                  CartItem.product_size_id == item.product_size_id))
            if row and row.quantity <= item.quantity:
                db.delete(row)
            elif row:
                row.quantity -= item.quantity
    db.commit()
    return order


def signature(secret, body, supplied):
    return bool(secret and hmac.compare_digest(hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(),
                                               supplied))


@router.post("/payment/verify")
def verify(data: VerifyPayment, user=Depends(authenticated), db=Depends(database)):
    message = f"{data.razorpay_order_id}|{data.razorpay_payment_id}".encode()
    if not signature(settings.razorpay_key_secret, message, data.razorpay_signature):
        raise HTTPException(400, "Payment signature is invalid.")
    user_id = user.id
    order = db.scalar(select(Order).where(Order.user_id == user_id,
                                         Order.razorpay_order_id == data.razorpay_order_id))
    if not order:
        raise HTTPException(404, "Payment order not found.")
    if order.payment_status in {"PAID", "REVIEW"}:
        if order.razorpay_payment_id != data.razorpay_payment_id:
            raise HTTPException(409, "A different payment already settled this order.")
        return order_data(order)
    db.rollback()
    payment = gateway_request(gateway().payment.fetch, data.razorpay_payment_id, timeout=(3, 8))
    if payment.get("order_id") != data.razorpay_order_id or payment.get("id") != data.razorpay_payment_id:
        raise HTTPException(400, "Payment does not match this order.")
    return order_data(reconcile(db, payment, user_id))


def process_webhook(payload):
    payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
    with Session() as db:
        try:
            reconcile(db, payment)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise


@router.post("/payment/webhook")
async def webhook(request: Request):
    from starlette.concurrency import run_in_threadpool

    body = await request.body()
    if not signature(settings.razorpay_webhook_secret, body, request.headers.get("X-Razorpay-Signature", "")):
        raise HTTPException(400, "Invalid webhook signature.")
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError):
        raise HTTPException(400, "Invalid webhook body.")
    if payload.get("event") == "payment.captured":
        await run_in_threadpool(process_webhook, payload)
    return {"received": True}

