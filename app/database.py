from collections.abc import Generator
import time

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
if settings.mysql_host:
    if not settings.mysql_user or not settings.mysql_database or not settings.mysql_password:
        raise RuntimeError("MYSQL_USER, MYSQL_DATABASE and MYSQL_PASSWORD are required when MYSQL_HOST is set")
    database_url = URL.create(
        "mysql+pymysql",
        username=settings.mysql_user,
        password=settings.mysql_password,
        host=settings.mysql_host,
        port=settings.mysql_port,
        database=settings.mysql_database,
        query={"charset": "utf8mb4"},
    )
else:
    database_url = settings.database_url

connect_args = {"check_same_thread": False} if str(database_url).startswith("sqlite") else {}
engine_options = {"connect_args": connect_args}
if str(database_url).startswith("mysql+"):
    engine_options.update({"pool_pre_ping": True, "pool_recycle": 1800})
engine = create_engine(database_url, **engine_options)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    from .models import Conversation, Message, User  # noqa: F401

    attempts = 30 if settings.mysql_host else 1
    for attempt in range(attempts):
        try:
            Base.metadata.create_all(bind=engine)
            return
        except OperationalError:
            if attempt + 1 == attempts:
                raise
            time.sleep(2)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
