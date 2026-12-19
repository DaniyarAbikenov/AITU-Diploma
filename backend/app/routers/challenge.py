"""The weekly challenge and its push reminders (services/challenge.py, services/push.py)."""
from fastapi import APIRouter, Depends
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import PushSubscription, User
from app.schemas import ChallengeIn, ChallengeOut, Ok, PushKeyOut, PushSubscriptionIn
from app.services import challenge as challenge_svc
from app.services import push
from app.services.features import gate

router = APIRouter(tags=["challenge"])


def _out(db: Session, u: User) -> ChallengeOut:
    state = challenge_svc.state(db, u)
    return ChallengeOut(current=state, choices=[] if state and not state["finished"] else challenge_svc.choices(db, u))


@router.get("/challenge", response_model=ChallengeOut, dependencies=[Depends(gate("challenge"))])
def get_challenge(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(db, u)


@router.post("/challenge", response_model=ChallengeOut, dependencies=[Depends(gate("challenge"))])
def start_challenge(body: ChallengeIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    """Starts a seven-day challenge today; the one before it is replaced."""
    challenge_svc.start(db, u, body.category, body.limit)
    db.commit()
    return _out(db, u)


@router.delete("/challenge", response_model=ChallengeOut, dependencies=[Depends(gate("challenge"))])
def stop_challenge(u: User = Depends(current_user), db: Session = Depends(get_db)):
    challenge_svc.stop(db, u)
    db.commit()
    return _out(db, u)


@router.get("/push/key", response_model=PushKeyOut)
def push_key(u: User = Depends(current_user)):
    """The public key a browser subscribes with; null while reminders are not configured on the server."""
    return PushKeyOut(key=push.public_key())


@router.post("/push/subscriptions", response_model=Ok)
def add_subscription(body: PushSubscriptionIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    push.subscribe(db, u, body.endpoint)
    db.commit()
    return Ok()


@router.delete("/push/subscriptions", response_model=Ok)
def remove_subscriptions(u: User = Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == u.id))
    db.commit()
    return Ok()
