import secrets
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, get_optional_user
from app.models import Cart, CartItem, Coupon, Order, OrderItem, Payment, ProductVariant, User
from app.schemas import CheckoutCreate, CheckoutQuoteCreate, CheckoutQuoteOut, OrderOut

router = APIRouter(tags=["orders"])


def _calculate_quote(db: Session, items: list, coupon_code: str | None, *, lock: bool) -> tuple[list[ProductVariant], dict[int, int], Decimal, Decimal, Decimal, str | None, Coupon | None]:
    quantities: dict[int, int] = {}
    for line in items:
        quantities[line.variant_id] = quantities.get(line.variant_id, 0) + line.quantity
    if any(quantity > 50 for quantity in quantities.values()):
        raise HTTPException(status_code=422, detail="A package quantity cannot exceed 50.")

    statement = select(ProductVariant).where(ProductVariant.id.in_(quantities)).options(selectinload(ProductVariant.product))
    if lock:
        statement = statement.with_for_update()
    variants = list(db.scalars(statement).all())
    if len(variants) != len(quantities):
        raise HTTPException(status_code=404, detail="One or more selected packages no longer exist.")
    for variant in variants:
        if not variant.product.is_active:
            raise HTTPException(status_code=409, detail=f"{variant.product.name} is no longer available.")
        if variant.stock_quantity < quantities[variant.id]:
            raise HTTPException(status_code=409, detail=f"Not enough stock for {variant.product.name}.")

    subtotal = sum((variant.price_pkr * quantities[variant.id] for variant in variants), Decimal("0.00")).quantize(Decimal("0.01"))
    delivery = (Decimal("0.00") if subtotal >= settings.free_shipping_threshold_pkr else Decimal(settings.shipping_fee_pkr)).quantize(Decimal("0.01"))
    discount = Decimal("0.00")
    normalized_code = coupon_code.strip().upper() if coupon_code and coupon_code.strip() else None
    coupon = None
    if normalized_code:
        statement = select(Coupon).where(Coupon.code == normalized_code)
        if lock:
            statement = statement.with_for_update()
        coupon = db.scalar(statement)
        if coupon is None or not coupon.is_active:
            raise HTTPException(status_code=422, detail="This discount code is not valid.")
        if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
            raise HTTPException(status_code=422, detail="This discount code has reached its usage limit.")
        if subtotal < coupon.minimum_order_pkr:
            raise HTTPException(status_code=422, detail=f"This code requires a minimum order of PKR {coupon.minimum_order_pkr}.")
        discount = subtotal * coupon.discount_value / Decimal("100") if coupon.discount_type == "percent" else coupon.discount_value
        discount = min(discount, subtotal).quantize(Decimal("0.01"))
    return variants, quantities, subtotal, delivery, discount, normalized_code, coupon


@router.post("/checkout/quote", response_model=CheckoutQuoteOut)
def checkout_quote(payload: CheckoutQuoteCreate, db: Annotated[Session, Depends(get_db)]) -> CheckoutQuoteOut:
    _, _, subtotal, delivery, discount, coupon_code, _ = _calculate_quote(
        db, payload.items, payload.coupon_code, lock=False
    )
    return CheckoutQuoteOut(
        subtotal_pkr=subtotal,
        delivery_fee_pkr=delivery,
        discount_pkr=discount,
        total_pkr=max(Decimal("0.00"), subtotal + delivery - discount).quantize(Decimal("0.01")),
        coupon_code=coupon_code,
    )


@router.post("/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def checkout(
    payload: CheckoutCreate,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[User | None, Depends(get_optional_user)],
) -> Order:
    variants, quantities, subtotal, delivery, discount, coupon_code, coupon = _calculate_quote(
        db, payload.items, payload.coupon_code, lock=True
    )

    order_number = f"FOH-{secrets.token_hex(4).upper()}"
    order = Order(
        order_number=order_number,
        user_id=user.id if user else None,
        customer_name=payload.customer_name.strip(),
        phone=payload.phone.strip(),
        email=str(payload.email) if payload.email else None,
        address_line=payload.address_line.strip(),
        city=payload.city.strip(),
        instructions=payload.instructions.strip(),
        payment_method=payload.payment_method,
        subtotal_pkr=subtotal,
        delivery_fee_pkr=delivery,
        discount_pkr=discount,
        total_pkr=max(Decimal("0.00"), subtotal + delivery - discount).quantize(Decimal("0.01")),
        coupon_code=coupon_code,
        items=[
            OrderItem(
                product_id=variant.product_id,
                variant_id=variant.id,
                product_name=variant.product.name,
                weight_grams=variant.weight_grams,
                quantity=quantities[variant.id],
                unit_price_pkr=variant.price_pkr,
            )
            for variant in variants
        ],
        payment=Payment(
            method=payload.payment_method,
            status="pending" if payload.payment_method == "cash_on_delivery" else "awaiting_bank_transfer",
        ),
    )
    for variant in variants:
        variant.stock_quantity -= quantities[variant.id]
    if coupon:
        coupon.used_count += 1
    if user:
        cart = db.scalar(select(Cart).where(Cart.user_id == user.id).options(selectinload(Cart.items)))
        if cart:
            for cart_item in list(cart.items):
                db.delete(cart_item)
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/orders/track/{order_number}", response_model=OrderOut)
def track_order(
    order_number: str,
    phone: str = Query(min_length=7, max_length=32),
    db: Session = Depends(get_db),
) -> Order:
    order = db.scalar(
        select(Order).options(selectinload(Order.items)).where(
            Order.order_number == order_number.upper(), Order.phone == phone.strip()
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="No order found with that order number and phone number.")
    return order


@router.get("/orders/mine", response_model=list[OrderOut])
def my_orders(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[Order]:
    return list(db.scalars(
        select(Order).options(selectinload(Order.items))
        .where(Order.user_id == user.id).order_by(Order.created_at.desc())
    ).all())


@router.post("/orders/{order_number}/cancel", response_model=OrderOut)
def cancel_order(
    order_number: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> Order:
    order = db.scalar(
        select(Order).options(selectinload(Order.items), selectinload(Order.payment))
        .where(Order.order_number == order_number, Order.user_id == user.id)
        .with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending orders can be cancelled.")
    order.status = "cancelled"
    if order.payment:
        order.payment.status = "cancelled"
    for item in order.items:
        variant = db.get(ProductVariant, item.variant_id) if item.variant_id else None
        if variant:
            variant.stock_quantity += item.quantity
    db.commit()
    db.refresh(order)
    return order
