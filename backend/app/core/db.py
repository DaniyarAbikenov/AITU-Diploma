from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

_url = make_url(settings.database_url)
if _url.drivername == "postgresql":
    # Managed providers typically return a URL without the SQLAlchemy driver suffix.
    _url = _url.set(drivername="postgresql+psycopg")
_connect_args = {"check_same_thread": False} if _url.get_backend_name() == "sqlite" else {}
# a screen asks for about thirty things at once; the SQLAlchemy default (5 + 10) made the rest wait for a free connection
# DB_POOL_SIZE / DB_MAX_OVERFLOW: with several workers or instances the sum over all of them must stay under
# max_connections of PostgreSQL (docs/deployment.md, «Масштабирование»); the defaults are the single-instance values
_pool = ({} if _url.get_backend_name() == "sqlite" else
         {"pool_size": settings.db_pool_size, "max_overflow": settings.db_max_overflow, "pool_pre_ping": True})
engine = create_engine(_url, connect_args=_connect_args, **_pool)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
