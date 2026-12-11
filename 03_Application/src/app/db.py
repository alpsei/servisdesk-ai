"""Veritabanı bağlantısı: SQLite (WAL) + SQLAlchemy."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.domain.text import lower_tr


class Base(DeclarativeBase):
    """Tüm modellerin ortak tabanı."""


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):
        # pysqlite BEGIN'i kendisi (ve geç) gönderir; transaction sınırını biz yönetelim.
        dbapi_connection.isolation_level = None
        # SQLite'ın lower() fonksiyonu ASCII dışını küçültmez; Türkçe arama için ekliyoruz.
        dbapi_connection.create_function("tr_lower", 1, lower_tr, deterministic=True)
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")  # okuyucu yazıcıyı bloklamaz
        cursor.execute("PRAGMA foreign_keys=ON")  # SQLite'ta varsayılan kapalıdır
        cursor.execute("PRAGMA busy_timeout=5000")  # kilitte 5 sn bekle
        cursor.execute("PRAGMA synchronous=NORMAL")  # WAL ile güvenli ve hızlı
        cursor.close()

    @event.listens_for(engine, "begin")
    def _begin(connection):
        # Yazan işlemler (write=True) kilidi hemen alır (BEGIN IMMEDIATE): iki yazıcı sıraya girer,
        # "oku sonra yaz" yarışı (stok, takip no) oluşmaz. Okuyucular normal BEGIN kullanır.
        mode = "IMMEDIATE" if connection.get_execution_options().get("write") else "DEFERRED"
        connection.exec_driver_sql(f"BEGIN {mode}")

    return engine


def make_write_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Servis katmanı yazma işlemleri için: her transaction BEGIN IMMEDIATE ile başlar."""
    return make_session_factory(engine.execution_options(write=True))


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)
