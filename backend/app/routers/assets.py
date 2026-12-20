"""Property, capital, the report for a bank."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.inputs import PathId
from app.core.security import current_user
from app.deps import documented
from app.models import User
from app.schemas import AssetIn, AssetOut, AssetPatch, CapitalOut, Ok
from app.schemas.calculated import BankReportOut
from app.services import asset_edit, capital_report

router = APIRouter(tags=["assets"])


@router.get("/assets", response_model=list[AssetOut])
def assets(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return asset_edit.list_assets(db, u)


@router.post("/assets", response_model=AssetOut, status_code=201)
def add_asset(body: AssetIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return asset_edit.add_asset(db, u, body)


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def update_asset(asset_id: PathId, body: AssetPatch, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return asset_edit.update_asset(db, u, asset_id, body)


@router.delete("/assets/{asset_id}", response_model=Ok)
def delete_asset(asset_id: PathId, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return asset_edit.delete_asset(db, u, asset_id)


@router.get("/capital", response_model=CapitalOut)
def capital(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return capital_report.capital(db, u)


@router.get("/report/bank", responses=documented(BankReportOut))
def bank_report(sections: str = Query(default=",".join(capital_report.SECTIONS), max_length=80), u: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Data for the PDF a person gives to a bank or a lender. The user picks the sections; raw operations are never
    included. Every number states the date it stands on and the model that estimated the resilience."""
    return capital_report.bank_report(db, u, sections)
