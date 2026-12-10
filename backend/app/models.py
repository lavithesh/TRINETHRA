from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base, now


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    phone = Column(String(20), nullable=False)
    password_hash = Column(String(60), nullable=False)
    role = Column(String(10), default="USER", nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)


class LoginSession(Base):
    __tablename__ = "sessions"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    session_token_hash = Column(String(64), unique=True, nullable=False)
    expires_at = Column(DateTime, index=True, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    user = relationship(User)


class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
    category = Column(String(40), index=True, nullable=False)
    original_price = Column(Numeric(10, 2))
    selling_price = Column(Numeric(10, 2), nullable=False)
    image_url = Column(String(1024), nullable=False)
    cloudinary_public_id = Column(String(255))
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, onupdate=now, nullable=False)
    sizes = relationship("ProductSize", order_by="ProductSize.id")


class ProductSize(Base):
    __tablename__ = "product_sizes"
    __table_args__ = (UniqueConstraint("product_id", "size"),)
    id = Column(Integer, primary_key=True)
    product_id = Column(ForeignKey("products.id"), nullable=False)
    size = Column(String(20), nullable=False)
    stock = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    product = relationship(Product, overlaps="sizes")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("user_id", "product_size_id"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    product_size_id = Column(ForeignKey("product_sizes.id"), nullable=False)
    quantity = Column(Integer, nullable=False)
    variant = relationship(ProductSize)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("user_id", "checkout_key"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    checkout_key = Column(String(36), nullable=False)
    from_cart = Column(Boolean, nullable=False)
    customer_name = Column(String(100), nullable=False)
    phone = Column(String(20), nullable=False)
    house_number = Column(String(100), nullable=False)
    street_address = Column(String(250), nullable=False)
    landmark = Column(String(120), default="", nullable=False)
    city = Column(String(100), nullable=False)
    district = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    pincode = Column(String(6), nullable=False)
    total_amount = Column(Numeric(10, 2), nullable=False)
    delivery_charge = Column(Numeric(10, 2), nullable=False)
    razorpay_order_id = Column(String(80), unique=True)
    razorpay_payment_id = Column(String(80), unique=True)
    payment_status = Column(String(20), default="PENDING", nullable=False)
    order_status = Column(String(20), default="PENDING", nullable=False)
    expires_at = Column(DateTime, index=True, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    placed_at = Column(DateTime)
    status_updated_at = Column(DateTime)
    items = relationship("OrderItem", order_by="OrderItem.id")


class OrderMessage(Base):
    __tablename__ = "order_messages"
    id = Column(Integer, primary_key=True)
    order_id = Column(ForeignKey("orders.id"), index=True, nullable=False)
    sender_role = Column(String(10), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)


class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True)
    order_id = Column(ForeignKey("orders.id"), nullable=False)
    product_id = Column(ForeignKey("products.id"), nullable=False)
    product_size_id = Column(ForeignKey("product_sizes.id"), nullable=False)
    product_name = Column(String(120), nullable=False)
    product_image_url = Column(String(1024), nullable=False)
    size = Column(String(20), nullable=False)
    quantity = Column(Integer, nullable=False)
    price = Column(Numeric(10, 2), nullable=False)

