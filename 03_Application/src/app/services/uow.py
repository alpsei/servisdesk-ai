"""Tek transaction: başarıyla biterse commit, hata olursa tamamı geri alınır."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def write_transaction(factory: sessionmaker[Session]) -> Iterator[Session]:
    """`factory` = app.state.write_session_factory (BEGIN IMMEDIATE ile başlar)."""
    with factory() as db:
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
