import io
import logging

import cloudinary
from cloudinary import uploader
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from .auth import admin, profile
from .catalog import list_products
from .database import database, now, settings
from .inventory import expire_reservations, locked_variants, product_data
from .models import Order, OrderItem, OrderMessage, Product, ProductSize, User
from .order_messages import add_message, messages_for
from .orders import order_data
from .schemas import OrderMessageInput, ProductInput, UpdateStatus

router = APIRouter(prefix="/admin", dependencies=[Depends(admin)])
logger = logging.getLogger(__name__)
MAX_IMAGE_SIZE = 5 * 1024 * 1024


def cloud_config():
    if not all((settings.cloudinary_cloud_name, settings.cloudinary_api_key, settings.cloudinary_api_secret)):
        raise HTTPException(503, "Image uploads are unavailable until Cloudinary is configured.")
    cloudinary.config(cloud_name=settings.cloudinary_cloud_name, api_key=settings.cloudinary_api_key,
                      api_secret=settings.cloudinary_api_secret, secure=True)


def upload(image):
    data = image.file.read(MAX_IMAGE_SIZE + 1)
    if not data or len(data) > MAX_IMAGE_SIZE:
        raise HTTPException(422, "Select a JPEG, PNG or WebP image up to 5 MB.")
    try:
        with Image.open(io.BytesIO(data)) as decoded:
            if decoded.format not in {"JPEG", "PNG", "WEBP"} or decoded.width * decoded.height > 25000000:
                raise ValueError("Unsupported image")
            decoded.verify()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Select a valid JPEG, PNG or WebP image up to 25 megapixels.")
    cloud_config()
    try:
        result = uploader.upload(data, folder="trinethra", resource_type="image")
    except Exception as exc:
        raise HTTPException(502, "Image upload failed. Try again.") from exc
    return (result["secure_url"].replace("/image/upload/", "/image/upload/f_auto,q_auto,c_limit,w_1200/", 1),
            result["public_id"])


def delete_unused_image(db, url, public_id):
    if not public_id:
        return
    if db.scalar(select(Product.id).where(Product.cloudinary_public_id == public_id).limit(1)):
        return
    if db.scalar(select(OrderItem.id).where(OrderItem.product_image_url == url).limit(1)):
        return
    try:
        cloud_config()
        uploader.destroy(public_id, invalidate=True)
    except Exception:
        logger.exception("Unable to delete unused Cloudinary image %s", public_id)


def get_product(db, product_id, lock=False):
    query = select(Product).where(Product.id == product_id)
    product = db.scalar(query.with_for_update() if lock else query)
    if not product:
        raise HTTPException(404, "Product not found.")
    return product


def save_product(db, data, image, product=None):
    try:
        values = ProductInput.model_validate_json(data)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors()[0]["msg"]) from exc
    if not product and not image:
        raise HTTPException(422, "An image is required.")
    old = (product.image_url, product.cloudinary_public_id) if product else ("", None)
    uploaded = upload(image) if image else None
    try:
        if not product:
            product = Product()
            db.add(product)
        for key, value in values.model_dump(exclude={"sizes"}).items():
            setattr(product, key, value)
        if uploaded:
            product.image_url, product.cloudinary_public_id = uploaded
        current = {variant.size: variant for variant in locked_variants(
            db, [variant.id for variant in product.sizes],
        ).values()} if product.id else {}
        desired = {variant.size: variant.stock for variant in values.sizes}
        for size, variant in current.items():
            variant.is_active = size in desired
            if size in desired:
                variant.stock = desired[size]
        for size in desired.keys() - current.keys():
            product.sizes.append(ProductSize(size=size, stock=desired[size]))
        db.commit()
    except Exception:
        db.rollback()
        if uploaded:
            delete_unused_image(db, *uploaded)
        raise
    if uploaded:
        delete_unused_image(db, *old)
    return product_data(product)


@router.get("/dashboard")
def dashboard(db=Depends(database)):
    expire_reservations(db)
    count = func.count
    metrics = select(
        select(count(Product.id)).where(Product.is_active.is_(True)).scalar_subquery().label("total_products"),
        select(count(User.id)).where(User.role == "USER").scalar_subquery().label("total_customers"),
        select(count(Order.id)).scalar_subquery().label("total_orders"),
        select(func.coalesce(func.sum(Order.total_amount), 0)).where(Order.payment_status == "PAID")
        .scalar_subquery().label("successful_sales"),
        select(count(Order.id)).where(
            Order.order_status.in_(["PENDING", "PLACED", "PROCESSING", "SHIPPED"])
            | (Order.payment_status == "REVIEW")
        ).scalar_subquery().label("pending_orders"),
        select(count(Product.id)).where(
            Product.is_active.is_(True),
            ~Product.sizes.any(ProductSize.is_active.is_(True) & (ProductSize.stock > 0)),
        ).scalar_subquery().label("out_of_stock"),
    )
    return dict(db.execute(metrics).mappings().one())


@router.get("/products")
def products(q: str = "", db=Depends(database)):
    expire_reservations(db)
    return list_products(db, q, active=False)


@router.get("/products/{product_id}")
def product(product_id: int, db=Depends(database)):
    return product_data(get_product(db, product_id))


@router.post("/products", status_code=201)
def add_product(data: str = Form(...), image: UploadFile = File(...), db=Depends(database)):
    return save_product(db, data, image)


@router.put("/products/{product_id}")
def update_product(product_id: int, data: str = Form(...), image: UploadFile | None = File(None),
                   db=Depends(database)):
    expire_reservations(db)
    return save_product(db, data, image, get_product(db, product_id, lock=True))


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(product_id: int, db=Depends(database)):
    product = get_product(db, product_id, lock=True)
    locked_variants(db, [variant.id for variant in product.sizes])
    old = (product.image_url, product.cloudinary_public_id)
    product.is_active = False
    if old[1]:
        product.cloudinary_public_id = None
        product.image_url = ""
    db.commit()
    delete_unused_image(db, *old)


@router.get("/orders")
def orders(db=Depends(database)):
    expire_reservations(db)
    latest = (select(OrderMessage.order_id, func.max(OrderMessage.id).label("message_id"))
              .group_by(OrderMessage.order_id).subquery())
    query = (select(Order, OrderMessage.sender_role)
             .outerjoin(latest, Order.id == latest.c.order_id)
             .outerjoin(OrderMessage, OrderMessage.id == latest.c.message_id)
             .options(selectinload(Order.items))
             .order_by(Order.id.desc()))
    return [{**order_data(order), "needs_reply": sender == "USER"} for order, sender in db.execute(query)]


@router.get("/orders/{order_id}/messages")
def customer_messages(order_id: int, db=Depends(database)):
    if not db.get(Order, order_id):
        raise HTTPException(404, "Order not found.")
    return messages_for(db, order_id)


@router.post("/orders/{order_id}/messages", status_code=201)
def reply_to_customer(order_id: int, data: OrderMessageInput, db=Depends(database)):
    if not db.get(Order, order_id):
        raise HTTPException(404, "Order not found.")
    return add_message(db, order_id, "ADMIN", data.body)


@router.patch("/orders/{order_id}/status")
def update_order(order_id: int, data: UpdateStatus, db=Depends(database)):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if not order:
        raise HTTPException(404, "Order not found.")
    if order.payment_status != "PAID":
        raise HTTPException(409, "Only paid orders can be updated.")
    if order.order_status != data.order_status:
        order.order_status = data.order_status
        order.status_updated_at = now()
    db.commit()
    return order_data(order)


@router.get("/customers")
def customers(db=Depends(database)):
    return [profile(user) for user in db.scalars(select(User).where(User.role == "USER").order_by(User.id.desc()))]

