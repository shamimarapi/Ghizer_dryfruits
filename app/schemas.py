from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=10, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    email: EmailStr
    phone: str | None
    role: str
    created_at: datetime


class AddressCreate(BaseModel):
    label: str = Field(default="Home", min_length=1, max_length=50)
    recipient_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32)
    address_line: str = Field(min_length=5, max_length=300)
    city: str = Field(min_length=2, max_length=100)
    is_default: bool = False


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    label: str
    recipient_name: str
    phone: str
    address_line: str
    city: str
    is_default: bool


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    description: str
    image_url: str


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str = Field(default="", max_length=300)
    image_url: str = Field(default="", max_length=500)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)
    image_url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def reject_null_updates(self) -> "CategoryUpdate":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Category fields cannot be cleared with null.")
        return self


class VariantCreate(BaseModel):
    weight_grams: int = Field(gt=0, le=10000)
    price_pkr: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    compare_at_price_pkr: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    stock_quantity: int = Field(default=0, ge=0)


class VariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    weight_grams: int
    price_pkr: Decimal
    compare_at_price_pkr: Decimal | None
    stock_quantity: int


class ProductImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    image_url: str
    alt_text: str
    sort_order: int


class ProductCreate(BaseModel):
    category_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=180)
    slug: str = Field(min_length=2, max_length=200, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    sku: str = Field(min_length=2, max_length=64)
    description: str = Field(default="", max_length=5000)
    base_price_pkr: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    image_url: str = Field(default="", max_length=500)
    is_active: bool = True
    is_featured: bool = False
    variants: list[VariantCreate] = Field(min_length=1, max_length=10)

    @field_validator("variants")
    @classmethod
    def unique_weights(cls, variants: list[VariantCreate]) -> list[VariantCreate]:
        weights = [variant.weight_grams for variant in variants]
        if len(weights) != len(set(weights)):
            raise ValueError("Each product must have unique package weights.")
        return variants


class ProductUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=5000)
    base_price_pkr: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    image_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    is_featured: bool | None = None

    @model_validator(mode="after")
    def reject_null_updates(self) -> "ProductUpdate":
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Product fields cannot be cleared with null.")
        return self


class VariantUpdate(BaseModel):
    price_pkr: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    compare_at_price_pkr: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    stock_quantity: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def reject_null_updates(self) -> "VariantUpdate":
        if any(field in self.model_fields_set and getattr(self, field) is None
               for field in ("price_pkr", "stock_quantity")):
            raise ValueError("Package fields cannot be cleared with null.")
        return self



class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category_id: int
    name: str
    slug: str
    sku: str
    description: str
    base_price_pkr: Decimal
    image_url: str
    is_active: bool
    is_featured: bool
    rating: Decimal
    created_at: datetime
    category: CategoryOut
    variants: list[VariantOut]
    images: list[ProductImageOut] = Field(default_factory=list)


class CartItemCreate(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: int = Field(default=1, ge=1, le=50)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartLineOut(BaseModel):
    item_id: int
    variant_id: int
    product_id: int
    product_name: str
    image_url: str
    weight_grams: int
    unit_price_pkr: Decimal
    quantity: int
    line_total_pkr: Decimal
    stock_quantity: int


class CartOut(BaseModel):
    items: list[CartLineOut]
    subtotal_pkr: Decimal


class CheckoutLine(BaseModel):
    variant_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=50)


class CheckoutQuoteCreate(BaseModel):
    coupon_code: str | None = Field(default=None, max_length=40)
    items: list[CheckoutLine] = Field(min_length=1, max_length=50)


class CheckoutQuoteOut(BaseModel):
    subtotal_pkr: Decimal
    delivery_fee_pkr: Decimal
    discount_pkr: Decimal
    total_pkr: Decimal
    coupon_code: str | None


class CheckoutCreate(BaseModel):
    customer_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=7, max_length=32)
    email: EmailStr | None = None
    address_line: str = Field(min_length=5, max_length=300)
    city: str = Field(min_length=2, max_length=100)
    instructions: str = Field(default="", max_length=500)
    payment_method: str = Field(pattern=r"^(cash_on_delivery|bank_transfer)$")
    coupon_code: str | None = Field(default=None, max_length=40)
    items: list[CheckoutLine] = Field(min_length=1, max_length=50)


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_name: str
    weight_grams: int
    quantity: int
    unit_price_pkr: Decimal


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_number: str
    customer_name: str
    phone: str
    email: str | None
    address_line: str
    city: str
    instructions: str
    status: str
    payment_method: str
    subtotal_pkr: Decimal
    delivery_fee_pkr: Decimal
    discount_pkr: Decimal
    total_pkr: Decimal
    coupon_code: str | None
    created_at: datetime
    items: list[OrderItemOut]


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(pending|confirmed|processing|shipped|delivered|cancelled)$")


class CouponCreate(BaseModel):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    discount_type: str = Field(pattern=r"^(percent|fixed)$")
    discount_value: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    minimum_order_pkr: Decimal = Field(default=0, ge=0, max_digits=10, decimal_places=2)
    usage_limit: int | None = Field(default=None, ge=1)

    @field_validator("discount_value")
    @classmethod
    def valid_percent(cls, value: Decimal, info) -> Decimal:
        if info.data.get("discount_type") == "percent" and value > 100:
            raise ValueError("Percentage discounts cannot exceed 100.")
        return value


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class NewsletterCreate(BaseModel):
    email: EmailStr


class DashboardOut(BaseModel):
    total_sales_pkr: Decimal
    order_count: int
    customer_count: int
    pending_orders: int
