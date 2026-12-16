from decimal import Decimal
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_admin
from app.models import Category, Coupon, Order, OrderItem, Product, ProductImage, ProductVariant, Review, User
from app.schemas import (
    CategoryCreate, CategoryOut, CategoryUpdate, CouponCreate, DashboardOut, OrderOut, OrderStatusUpdate,
    ProductCreate, ProductOut, ProductUpdate,
    VariantUpdate,
)

router = APIRouter(prefix="/admin", tags=["administration"], dependencies=[Depends(require_admin)])
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
ALLOWED_IMAGE_SIGNATURES = (
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"RIFF", ".webp"),
)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(db: Annotated[Session, Depends(get_db)]) -> DashboardOut:
    sales = db.scalar(select(func.coalesce(func.sum(Order.total_pkr), 0)).where(Order.status == "delivered"))
    orders = db.scalar(select(func.count(Order.id))) or 0
    customers = db.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0
    pending = db.scalar(select(func.count(Order.id)).where(Order.status == "pending")) or 0
    return DashboardOut(total_sales_pkr=sales, order_count=orders, customer_count=customers, pending_orders=pending)


@router.get("/products", response_model=list[ProductOut])
def admin_products(db: Annotated[Session, Depends(get_db)]) -> list[Product]:
    return list(db.scalars(select(Product).options(selectinload(Product.category), selectinload(Product.variants)).order_by(Product.name)).all())


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, db: Annotated[Session, Depends(get_db)]) -> Product:
    if db.get(Category, payload.category_id) is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    if db.scalar(select(Product.id).where((Product.slug == payload.slug) | (Product.sku == payload.sku))):
        raise HTTPException(status_code=409, detail="A product with that slug or SKU already exists.")
    data = payload.model_dump()
    variants = data.pop("variants")
    product = Product(**data, variants=[ProductVariant(**variant) for variant in variants])
    db.add(product)
    db.commit()
    return db.scalar(select(Product).options(selectinload(Product.category), selectinload(Product.variants)).where(Product.id == product.id))


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductUpdate, db: Annotated[Session, Depends(get_db)]) -> Product:
    product = db.scalar(select(Product).options(selectinload(Product.category), selectinload(Product.variants)).where(Product.id == product_id))
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "category_id" in updates and db.get(Category, updates["category_id"]) is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    for field, value in updates.items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_product(product_id: int, db: Annotated[Session, Depends(get_db)]) -> None:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    product.is_active = False
    db.commit()


@router.patch("/variants/{variant_id}/stock")
def update_stock(variant_id: int, quantity: int, db: Annotated[Session, Depends(get_db)]) -> dict[str, int]:
    if quantity < 0:
        raise HTTPException(status_code=422, detail="Stock quantity cannot be negative.")
    variant = db.get(ProductVariant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Product package not found.")
    variant.stock_quantity = quantity
    db.commit()
    return {"variant_id": variant.id, "stock_quantity": variant.stock_quantity}


@router.patch("/variants/{variant_id}")
def update_variant(variant_id: int, payload: VariantUpdate, db: Annotated[Session, Depends(get_db)]) -> dict[str, int | Decimal | None]:
    variant = db.get(ProductVariant, variant_id)
    if variant is None:
        raise HTTPException(status_code=404, detail="Product package not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(variant, field, value)
    db.commit()
    return {
        "variant_id": variant.id,
        "price_pkr": variant.price_pkr,
        "compare_at_price_pkr": variant.compare_at_price_pkr,
        "stock_quantity": variant.stock_quantity,
    }


@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate, db: Annotated[Session, Depends(get_db)]) -> Category:
    if db.scalar(select(Category.id).where((Category.slug == payload.slug) | (Category.name == payload.name))):
        raise HTTPException(status_code=409, detail="A category with that name or slug already exists.")
    category = Category(**payload.model_dump())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, payload: CategoryUpdate, db: Annotated[Session, Depends(get_db)]) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates:
        conflict = db.scalar(select(Category.id).where(Category.name == updates["name"], Category.id != category_id))
        if conflict:
            raise HTTPException(status_code=409, detail="A category with that name already exists.")
    for field, value in updates.items():
        setattr(category, field, value)
    db.commit()
    db.refresh(category)
    return category


@router.get("/orders", response_model=list[OrderOut])
def admin_orders(db: Annotated[Session, Depends(get_db)]) -> list[Order]:
    return list(db.scalars(select(Order).options(selectinload(Order.items)).order_by(Order.created_at.desc()).limit(200)).all())


@router.patch("/orders/{order_number}/status", response_model=OrderOut)
def update_order_status(order_number: str, payload: OrderStatusUpdate, db: Annotated[Session, Depends(get_db)]) -> Order:
    order = db.scalar(select(Order).options(selectinload(Order.items), selectinload(Order.payment)).where(Order.order_number == order_number).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.status == "cancelled" and payload.status != "cancelled":
        raise HTTPException(status_code=409, detail="A cancelled order cannot be reopened.")
    if payload.status == "cancelled" and order.status != "cancelled":
        if order.status in {"shipped", "delivered"}:
            raise HTTPException(status_code=409, detail="Shipped or delivered orders cannot be cancelled.")
        for item in order.items:
            variant = db.get(ProductVariant, item.variant_id) if item.variant_id else None
            if variant:
                variant.stock_quantity += item.quantity
    order.status = payload.status
    if order.payment:
        if payload.status == "cancelled":
            order.payment.status = "cancelled"
    db.commit()
    db.refresh(order)
    return order


@router.post("/coupons", status_code=status.HTTP_201_CREATED)
def create_coupon(payload: CouponCreate, db: Annotated[Session, Depends(get_db)]) -> dict:
    code = payload.code.upper()
    if db.scalar(select(Coupon.id).where(Coupon.code == code)):
        raise HTTPException(status_code=409, detail="That coupon code already exists.")
    coupon = Coupon(code=code, **payload.model_dump(exclude={"code"}))
    db.add(coupon)
    db.commit()
    return {"id": coupon.id, "code": coupon.code, "is_active": coupon.is_active}


@router.post("/products/{product_id}/images", status_code=status.HTTP_201_CREATED)
async def upload_product_image(
    product_id: int,
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
) -> dict[str, str]:
    product = db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    contents = await file.read(5 * 1024 * 1024 + 1)
    if len(contents) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Images must be 5 MB or smaller.")
    extension = None
    for signature, candidate_extension in ALLOWED_IMAGE_SIGNATURES:
        if contents.startswith(signature) and (candidate_extension != ".webp" or contents[8:12] == b"WEBP"):
            extension = candidate_extension
            break
    if extension is None:
        raise HTTPException(status_code=415, detail="Upload a valid PNG, JPEG, or WebP image.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    (UPLOAD_DIR / filename).write_bytes(contents)
    product.image_url = f"/uploads/{filename}"
    db.add(ProductImage(product_id=product.id, image_url=product.image_url, alt_text=product.name))
    db.commit()
    return {"image_url": product.image_url}


@router.get("/reviews")
def pending_reviews(db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    reviews = db.scalars(select(Review).options(selectinload(Review.user), selectinload(Review.product)).where(Review.is_approved.is_(False))).all()
    return [
        {"id": review.id, "product_id": review.product_id, "product_name": review.product.name,
         "customer_name": review.user.full_name, "rating": review.rating, "comment": review.comment}
        for review in reviews
    ]


@router.patch("/reviews/{review_id}/approve")
def approve_review(review_id: int, db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    review = db.get(Review, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    review.is_approved = True
    db.flush()
    average = db.scalar(select(func.avg(Review.rating)).where(Review.product_id == review.product_id, Review.is_approved.is_(True)))
    product = db.get(Product, review.product_id)
    product.rating = Decimal(str(average)).quantize(Decimal("0.1"))
    db.commit()
    return {"message": "Review approved."}
