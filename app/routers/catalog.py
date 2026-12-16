from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Category, Product
from app.schemas import CategoryOut, ProductOut

router = APIRouter(tags=["catalog"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Annotated[Session, Depends(get_db)]) -> list[Category]:
    return list(db.scalars(select(Category).order_by(Category.name)).all())


@router.get("/products", response_model=list[ProductOut])
def list_products(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=120),
    sort: str = Query(default="featured", pattern=r"^(featured|price_asc|price_desc|name|newest)$"),
    featured: bool | None = None,
    limit: int = Query(default=48, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[Product]:
    query = select(Product).options(selectinload(Product.category), selectinload(Product.variants)).where(Product.is_active.is_(True))
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.where((Product.name.ilike(term)) | (Product.description.ilike(term)) | (Product.sku.ilike(term)))
    if category:
        query = query.join(Product.category).where(Category.slug == category)
    if featured is not None:
        query = query.where(Product.is_featured.is_(featured))
    if sort == "price_asc":
        query = query.order_by(Product.base_price_pkr.asc())
    elif sort == "price_desc":
        query = query.order_by(Product.base_price_pkr.desc())
    elif sort == "name":
        query = query.order_by(Product.name.asc())
    elif sort == "newest":
        query = query.order_by(Product.created_at.desc())
    else:
        query = query.order_by(Product.is_featured.desc(), Product.name.asc())
    return list(db.scalars(query.offset(offset).limit(limit)).all())


@router.get("/products/{slug}", response_model=ProductOut)
def get_product(slug: str, db: Annotated[Session, Depends(get_db)]) -> Product:
    product = db.scalar(
        select(Product)
        .options(selectinload(Product.category), selectinload(Product.variants))
        .where(Product.slug == slug, Product.is_active.is_(True))
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return product
