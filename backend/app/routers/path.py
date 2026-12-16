"""«Мой путь»: level, XP, the five stations and the daily actions (app/services/path.py)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.schemas import PathEventIn, PathOut, PathSettingsIn, PathSyncOut
from app.services import path as path_svc

router = APIRouter(tags=["path"])


@router.get("/path", response_model=PathOut)
def get_path(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """What has been paid so far. Does not look at the data and never pays."""
    return path_svc.state(db, u)


@router.post("/path/sync", response_model=PathSyncOut)
def sync_path(u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Checks the stations against the user's data and pays each one at most once; `new` lists what was just paid."""
    return path_svc.sync(db, u)


@router.post("/path/event", response_model=PathSyncOut)
def path_event(body: PathEventIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Something only the client can tell: the overview was opened. Paid once a day, like every daily action."""
    return path_svc.sync(db, u, visit=body.type == "visit")


@router.patch("/path/settings", response_model=PathOut)
def path_settings(body: PathSettingsIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    u.companion_hidden = body.companionHidden
    db.commit()
    return path_svc.state(db, u)
