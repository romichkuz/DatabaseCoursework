"""Подключение к PostgreSQL через SQLAlchemy 2.0 (драйвер psycopg 3)."""
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

# connect_timeout: если PostgreSQL не запущен, ошибка появится через 5 секунд, а не «никогда»
_connect_args = {"connect_timeout": 5} if settings.database_url.startswith("postgresql") else {}

engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Одна сессия на один запрос; по выходу незавершённая транзакция откатывается."""
    with SessionLocal() as db:
        yield db


DbSession = Annotated[Session, Depends(get_db)]
