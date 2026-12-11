"""AI hattının okuma oturumu: SQLite `query_only` ile yazma veritabanı düzeyinde engellenir.

AI hattı kayıt değiştiremez (FR-11, BR-14): yalnız servis katmanının okuma fonksiyonlarını
çağırır; bu oturum bunu koddan bağımsız olarak veritabanı da zorlar. Denetim satırı ayrı
yazma fabrikasıyla yazılır (pipeline._audit).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def read_only_session(factory: sessionmaker[Session]) -> Iterator[Session]:
    with factory() as db:
        db.execute(text("PRAGMA query_only=ON"))
        try:
            yield db
        finally:
            db.execute(text("PRAGMA query_only=OFF"))  # havuza geri dönen bağlantı temiz kalır
