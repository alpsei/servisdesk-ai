"""Veritabanı bağlantısı: SQLite (WAL) + SQLAlchemy."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Tüm modellerin ortak tabanı."""


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")  # okuyucu yazıcıyı bloklamaz
        cursor.execute("PRAGMA foreign_keys=ON")  # SQLite'ta varsayılan kapalıdır
        cursor.execute("PRAGMA busy_timeout=5000")  # kilitte 5 sn bekle
        cursor.execute("PRAGMA synchronous=NORMAL")  # WAL ile güvenli ve hızlı
        cursor.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
