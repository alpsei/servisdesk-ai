"""Komut satırı: python -m app.cli create-user --role ... --email ... --name ...
               python -m app.cli seed   (katalog + örnek hesaplar + sentetik geçmiş)

Yeni hesap için geçici parola üretir ve YALNIZ ekrana bir kez yazar. Parola dosyaya,
loga veya veritabanına açık metin olarak yazılmaz; veritabanında yalnız hash saklanır.
"""

from __future__ import annotations

import argparse
import sys
from typing import TextIO

from sqlalchemy import func, select

from app.config import Config
from app.db import (
    Base,
    make_engine,
    make_session_factory,
    make_write_session_factory,
)
from app.models import ROLES, User
from app.security import generate_temp_password, hash_password
from app.services.seed import seed_database


def create_user(args: argparse.Namespace, out: TextIO) -> int:
    email = args.email.strip().lower()
    name = args.name.strip()
    if "@" not in email or not name:
        print("Hata: e-posta geçerli olmalı ve ad boş olmamalı.", file=out)
        return 2

    config = Config.from_env(require_secret=False)
    engine = make_engine(config.database_url)
    Base.metadata.create_all(engine)
    with make_session_factory(engine)() as db:
        if db.scalars(select(User).where(func.lower(User.email) == email)).first():
            print(f"Hata: {email} adresiyle kayıtlı bir hesap var.", file=out)
            return 1
        password = generate_temp_password()
        db.add(
            User(
                email=email,
                password_hash=hash_password(password),
                role=args.role,
                full_name=name,
                must_change_password=True,  # ilk girişte parola değiştirilmeli
            )
        )
        db.commit()

    print(f"Hesap oluşturuldu: {email} ({args.role})", file=out)
    print(f"Geçici parola (bir daha gösterilmez): {password}", file=out)
    print("İlk girişte parolanın değiştirilmesi istenecek.", file=out)
    return 0


def seed(out: TextIO) -> int:
    """Katalog, 20 hesap ve sentetik geçmiş. Tekrar çalıştırmak çift kayıt üretmez.

    Üretilen parolalar yalnız `out`a bir kez yazılır; dosyaya/loga/veritabanına açık metin gitmez.
    """
    config = Config.from_env(require_secret=False)
    engine = make_engine(config.database_url)
    Base.metadata.create_all(engine)
    result = seed_database(make_write_session_factory(engine))
    print(
        f"Katalog: +{result.devices_added} cihaz, +{result.products_added} ürün, "
        f"+{result.cpu_support_added} CPU destek satırı",
        file=out,
    )
    print(f"Hesap: +{result.users_added}; servis kaydı: +{result.services_added}", file=out)
    if result.credentials:
        print("Geçici parolalar (BİR DAHA GÖSTERİLMEZ; güvenli bir yere not alın):", file=out)
        for item in result.credentials:
            print(f"  {item.role:<10} {item.email:<28} {item.password}", file=out)
    else:
        print("Hesaplar zaten vardı; parola yeniden üretilmedi.", file=out)
    return 0


def main(argv: list[str] | None = None, out: TextIO | None = None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-user", help="Geçici parolalı yeni hesap oluşturur")
    create.add_argument("--role", required=True, choices=ROLES)
    create.add_argument("--email", required=True)
    create.add_argument("--name", required=True)
    sub.add_parser("seed", help="Katalog, örnek hesaplar ve sentetik geçmiş yükler")
    args = parser.parse_args(argv)
    if args.command == "seed":
        return seed(out)
    return create_user(args, out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler bozulmasın
    raise SystemExit(main())
