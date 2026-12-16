from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import NewsletterSubscriber
from app.schemas import NewsletterCreate

router = APIRouter(prefix="/newsletter", tags=["newsletter"])


@router.post("")
def subscribe(payload: NewsletterCreate, db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    email = str(payload.email).lower()
    subscriber = db.scalar(select(NewsletterSubscriber).where(NewsletterSubscriber.email == email))
    if subscriber is None:
        db.add(NewsletterSubscriber(email=email))
        db.commit()
        return {"message": "You're on the list. A thoughtful note from Faam is on its way."}
    return {"message": "You're already on the list. Thank you for being here."}
