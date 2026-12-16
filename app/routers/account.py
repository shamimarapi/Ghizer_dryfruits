from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Address, User, Wishlist
from app.schemas import AddressCreate, AddressOut

router = APIRouter(tags=["customer account"])


@router.get("/users/addresses", response_model=list[AddressOut])
def list_addresses(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> list[Address]:
    return list(db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.is_default.desc(), Address.id)).all())


@router.post("/users/addresses", response_model=AddressOut, status_code=status.HTTP_201_CREATED)
def create_address(payload: AddressCreate, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> Address:
    existing_addresses = list(db.scalars(select(Address).where(Address.user_id == user.id)).all())
    make_default = payload.is_default or not existing_addresses
    if make_default:
        for existing in existing_addresses:
            existing.is_default = False
    address_data = payload.model_dump()
    address_data["is_default"] = make_default
    address = Address(user_id=user.id, **address_data)
    db.add(address)
    db.commit()
    db.refresh(address)
    return address


@router.get("/wishlist", response_model=list[int])
def list_wishlist(user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> list[int]:
    return list(db.scalars(select(Wishlist.product_id).where(Wishlist.user_id == user.id)).all())


@router.post("/wishlist/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_wishlist(product_id: int, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> Response:
    from app.models import Product
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise HTTPException(status_code=404, detail="Product not found.")
    exists = db.scalar(select(Wishlist.id).where(Wishlist.user_id == user.id, Wishlist.product_id == product_id))
    if not exists:
        db.add(Wishlist(user_id=user.id, product_id=product_id))
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/wishlist/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_wishlist(product_id: int, user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]) -> Response:
    item = db.scalar(select(Wishlist).where(Wishlist.user_id == user.id, Wishlist.product_id == product_id))
    if item:
        db.delete(item)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
