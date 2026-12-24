"""Prices of the city: official and from people."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.schemas import PriceIn, PricesOut
from app.services import people_prices

router = APIRouter(prefix="/prices", tags=["macro"])


@router.get("", response_model=PricesOut)
def prices(city: str = Query(min_length=1, max_length=80), u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Per item: the official price, the median of several people (null while there are too few) and the person's own."""
    return people_prices.table(db, u, city)


@router.put("", response_model=PricesOut)
def put_price(body: PriceIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """The price the person saw in the city; no store is asked or kept. Replaces their earlier entry for the item."""
    return people_prices.put(db, u, body.city, body.item, body.price)


@router.delete("", response_model=PricesOut)
def delete_price(city: str = Query(min_length=1, max_length=80), item: str = Query(min_length=1, max_length=80),
                 u: User = Depends(current_user), db: Session = Depends(get_db)):
    return people_prices.remove(db, u, city, item)
