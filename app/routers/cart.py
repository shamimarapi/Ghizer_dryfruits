from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Cart, CartItem, ProductVariant, User
from app.schemas import CartItemCreate, CartItemUpdate, CartOut, CartLineOut

router = APIRouter(prefix="/cart", tags=["cart"])


def _get_cart(db: Session, user_id: int) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id).options(selectinload(Cart.items).selectinload(CartItem.variant).selectinload(ProductVariant.product)))
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def _cart_out(cart: Cart) -> CartOut:
    lines = []
    subtotal = Decimal("0")
    for item in cart.items:
        variant = item.variant
        product = variant.product
        total = variant.price_pkr * item.quantity
        subtotal += total
        lines.append(CartLineOut(
            item_id=item.id, variant_id=variant.id, product_id=product.id, product_name=product.name,
            image_url=product.image_url, weight_grams=variant.weight_grams,
            unit_price_pkr=variant.price_pkr, quantity=item.quantity,
            line_total_pkr=total, stock_quantity=variant.stock_quantity,
        ))
    return CartOut(items=lines, subtotal_pkr=subtotal)


@router.get("", response_model=CartOut)
def get_cart(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> CartOut:
    return _cart_out(_get_cart(db, user.id))


@router.post("/items", response_model=CartOut, status_code=status.HTTP_200_OK)
def add_item(payload: CartItemCreate, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> CartOut:
    variant = db.scalar(select(ProductVariant).where(ProductVariant.id == payload.variant_id).options(selectinload(ProductVariant.product)))
    if variant is None or not variant.product.is_active:
        raise HTTPException(status_code=404, detail="Product package not found.")
    cart = _get_cart(db, user.id)
    item = next((entry for entry in cart.items if entry.variant_id == variant.id), None)
    new_quantity = payload.quantity + (item.quantity if item else 0)
    if new_quantity > variant.stock_quantity:
        raise HTTPException(status_code=409, detail="The requested quantity is not available in stock.")
    if item:
        item.quantity = new_quantity
    else:
        cart.items.append(CartItem(variant_id=variant.id, quantity=payload.quantity))
    db.commit()
    return _cart_out(_get_cart(db, user.id))


@router.patch("/items/{item_id}", response_model=CartOut)
def update_item(item_id: int, payload: CartItemUpdate, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> CartOut:
    cart = _get_cart(db, user.id)
    item = next((entry for entry in cart.items if entry.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found.")
    if payload.quantity == 0:
        db.delete(item)
    elif payload.quantity > item.variant.stock_quantity:
        raise HTTPException(status_code=409, detail="The requested quantity is not available in stock.")
    else:
        item.quantity = payload.quantity
    db.commit()
    return _cart_out(_get_cart(db, user.id))


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item(item_id: int, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> Response:
    cart = _get_cart(db, user.id)
    item = next((entry for entry in cart.items if entry.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="Cart item not found.")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
