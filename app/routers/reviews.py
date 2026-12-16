from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Product, Review, User
from app.schemas import ReviewCreate

router = APIRouter(tags=["reviews"])


@router.get("/products/{product_id}/reviews")
def list_reviews(product_id: int, db: Annotated[Session, Depends(get_db)]) -> list[dict]:
    if db.get(Product, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    reviews = db.scalars(
        select(Review).where(Review.product_id == product_id, Review.is_approved.is_(True)).order_by(Review.created_at.desc())
    ).all()
    return [{"rating": review.rating, "comment": review.comment, "created_at": review.created_at} for review in reviews]


@router.post("/products/{product_id}/reviews", status_code=status.HTTP_201_CREATED)
def create_review(
    product_id: int,
    payload: ReviewCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    if db.get(Product, product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    existing = db.scalar(select(Review.id).where(Review.user_id == user.id, Review.product_id == product_id))
    if existing:
        raise HTTPException(status_code=409, detail="You have already reviewed this product.")
    review = Review(user_id=user.id, product_id=product_id, rating=payload.rating, comment=payload.comment.strip())
    db.add(review)
    db.commit()
    return {"message": "Your review has been submitted for approval."}
