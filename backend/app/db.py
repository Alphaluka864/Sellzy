from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import DATABASE_URL

_sqlite = DATABASE_URL.startswith("sqlite")
# pool_pre_ping + pool_recycle: serverless/free Postgres hosts (e.g. Neon) suspend when idle and drop connections;
# the pool must test a connection before use and replace old ones instead of failing the first request after a pause.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if _sqlite else {},
                       **({} if _sqlite else {"pool_pre_ping": True, "pool_recycle": 240, "pool_size": 5, "max_overflow": 5}))
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
