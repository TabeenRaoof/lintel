"""Database engine and sessions (SQLAlchemy 2)."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str):
    # SQLite (local dev and tests) needs this flag to be used from FastAPI's worker threads.
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def make_session_factory(engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def session_dependency(session_factory: sessionmaker[Session]):
    """A FastAPI dependency that gives each request its own session, closed afterwards."""

    def get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    return get_db
