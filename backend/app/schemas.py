import re
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

Category = Literal["Dresses", "Sarees", "Festive Wear"]
OrderStatus = Literal["PLACED", "PROCESSING", "SHIPPED", "DELIVERED", "CANCELLED"]


def validate_phone(value: str) -> str:
    if not re.fullmatch(r"[6-9][0-9]{9}", value):
        raise ValueError("Enter a 10-digit Indian mobile number starting with 6, 7, 8, or 9.")
    return value


Phone = Annotated[str, AfterValidator(validate_phone)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Money = Annotated[Decimal, Field(gt=0, max_digits=8, decimal_places=2)]


class Login(BaseModel):
    email: EmailStr
    admin_only: bool = False
    password: str = Field(min_length=1, max_length=72)


class Register(Login):
    name: ShortText
    phone: Phone
    confirm_password: str = Field(max_length=72)

    @model_validator(mode="after")
    def valid_password(self):
        if not 8 <= len(self.password.encode()) <= 72:
            raise ValueError("Use a password between 8 and 72 UTF-8 bytes.")
        if self.password != self.confirm_password:
            raise ValueError("Passwords must match.")
        return self


class Variant(BaseModel):
    size: Literal["XS", "S", "M", "L", "XL", "XXL", "Free Size"]
    stock: int = Field(ge=0, le=100000)


class ProductInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=3000)
    category: Category
    original_price: Money | None = None
    selling_price: Money
    sizes: list[Variant] = Field(min_length=1, max_length=7)

    @model_validator(mode="after")
    def validate_product(self):
        if self.original_price is not None and self.original_price < self.selling_price:
            raise ValueError("Original price must be at least the selling price.")
        if len({item.size for item in self.sizes}) != len(self.sizes):
            raise ValueError("Each size must be unique.")
        return self


class Quantity(BaseModel):
    quantity: int = Field(ge=1, le=20)


class CartInput(Quantity):
    product_size_id: int = Field(gt=0)


class Checkout(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    checkout_key: UUID
    customer_name: ShortText
    phone: Phone
    house_number: ShortText
    street_address: str = Field(min_length=1, max_length=250)
    landmark: str = Field(default="", max_length=120)
    city: ShortText
    district: ShortText
    state: ShortText
    pincode: str = Field(pattern=r"^[1-9][0-9]{5}$")
    item: CartInput | None = None


class VerifyPayment(BaseModel):
    razorpay_order_id: str = Field(pattern=r"^order_[A-Za-z0-9]+$", max_length=80)
    razorpay_payment_id: str = Field(pattern=r"^pay_[A-Za-z0-9]+$", max_length=80)
    razorpay_signature: str = Field(pattern=r"^[a-f0-9]{64}$")


class UpdateStatus(BaseModel):
    order_status: OrderStatus


class OrderMessageInput(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]

