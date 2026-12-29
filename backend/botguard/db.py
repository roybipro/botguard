"""Database engine and sessions."""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from botguard.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, pool_size=10)


def new_session() -> Session:
    return Session(get_engine(), expire_on_commit=False)


def session_dependency() -> Iterator[Session]:
    with new_session() as session:
        yield session
