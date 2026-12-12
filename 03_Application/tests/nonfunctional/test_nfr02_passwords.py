"""TC-N-02 (NFR-02): açık metin parola yok; parolalar argon2 özeti; günlüklerde parola yok."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text

from app.models import User

pytestmark = [pytest.mark.level("nfr")]


def _db_file(app) -> Path:
    return Path(app.state.config.database_url.removeprefix("sqlite:///"))


def _raw_bytes(app) -> bytes:
    """Veritabanı dosyası ve varsa WAL/SHM kardeşleri (diske yazılan her şey)."""
    app.state.engine.dispose()
    base = _db_file(app)
    blob = b""
    for suffix in ("", "-wal", "-shm"):
        part = Path(str(base) + suffix)
        if part.exists():
            blob += part.read_bytes()
    return blob


@pytest.mark.tc("TC-N-02")
@pytest.mark.req("NFR-02")
def test_every_password_field_is_an_argon2_hash_and_no_plaintext_is_stored(app, seeded, flow):
    # 1) Seed hesapları + servis kaydıyla oluşan geçici parolalı müşteri + parolası değişmiş müşteri
    created = flow.create()
    new_password = flow.activate(created)
    plaintexts = {c.password for c in seeded.result.credentials}
    plaintexts |= {created.temp_password, new_password}
    assert len(plaintexts) >= 20 and all(len(p) >= 8 for p in plaintexts)

    with app.state.session_factory() as db:
        users = list(db.scalars(select(User)))
        hashes = [u.password_hash for u in users]
    assert len(users) >= 20
    # 2) Her alan argon2 biçiminde ve düz metne eşit değil
    bad = [h[:12] for h in hashes if not h.startswith("$argon2")]
    assert bad == [], f"argon2 olmayan parola alanı: {bad}"
    assert not (set(hashes) & plaintexts)

    # 3) Hiçbir tablonun hiçbir metin sütununda (ve ham dosyada) parola düz metni geçmiyor
    with app.state.session_factory() as db:
        tables = inspect(db.get_bind()).get_table_names()
        for table in tables:
            for row in db.execute(text(f'SELECT * FROM "{table}"')):  # noqa: S608 - sabit tablo adı
                for value in row:
                    if isinstance(value, str):
                        assert not any(p in value for p in plaintexts), table
    raw = _raw_bytes(app)
    leaked = [p[:2] + "…" for p in plaintexts if p.encode() in raw]
    assert leaked == [], "ham veritabanı dosyasında düz metin parola bulundu"
    # sqlite3 ile bağımsız okuma: parola sütunu yalnız argon2 içerir
    with sqlite3.connect(_db_file(app)) as conn:
        values = [r[0] for r in conn.execute("SELECT password_hash FROM users")]
    assert all(v.startswith("$argon2") for v in values)


@pytest.mark.tc("TC-N-02")
@pytest.mark.req("NFR-02")
def test_logs_and_console_never_contain_known_passwords(
    app, seeded, flow, new_client, login, csrf_from, caplog, capsys
):
    caplog.set_level(logging.DEBUG)  # her düzeyde ve her kayıtçıda topla
    staff = seeded.credential("TECHNICIAN", 1)
    cust = seeded.credential("CUSTOMER", 2)
    known = {staff.password, cust.password}

    # başarılı + başarısız giriş, geçici parolalı müşteri yaratma, parola değiştirme
    client = new_client()
    assert login(client, staff.email, staff.password).status_code == 303
    created = client.post(
        "/services/new",
        data={
            "csrf_token": csrf_from(client, "/services/new"),
            "first_name": "Deneme",
            "last_name": "Kişi",
            "phone": "05320000001",
            "email": "nfr02@example.com",
            "device_type": "laptop",
            "brand": "Marka",
            "model": "Model",
            "serial_no": "SN-NFR02",
            "fault_description": "Ekran titriyor ve kapanıyor",
            "expected_delivery_date": "2027-01-15",
        },
    )
    page = created.text
    assert created.status_code == 200, created.text[:300]
    temp = flow.user_by_email("nfr02@example.com")
    assert temp is not None
    other = new_client()
    assert login(other, cust.email, "YANLIS-parola-123").status_code in (200, 400, 401, 403)
    assert login(other, cust.email, cust.password).status_code == 303
    known.add("YANLIS-parola-123")

    # sayfada gösterilen geçici parola bir kez gösterilir (ekran); günlüğe/konsola düşmemeli
    shown = _shown_temp_password(page)
    assert shown and len(shown) >= 12, "geçici parola ekranda bulunamadı: test anlamsız kalırdı"
    known.add(shown)
    log_text = "\n".join(
        [r.getMessage() for r in caplog.records]
        + [str(getattr(r, "exc_text", "") or "") for r in caplog.records]
    )
    console = capsys.readouterr()
    for secret in known:
        assert secret not in log_text, "parola günlükte"
        assert secret not in console.out + console.err, "parola konsolda"


def _shown_temp_password(html: str) -> str | None:
    import re

    found = re.search(r'class="secret">([^<]+)<', html)
    return found.group(1) if found else None


@pytest.mark.tc("TC-N-02")
@pytest.mark.req("NFR-02")
def test_scanner_control_detects_a_planted_plaintext_password(app, caplog):
    """Kontrol: tarama gerçekten sızıntı bulur (aksi hâlde 'temiz' sonucu bir şey kanıtlamaz)."""
    from app.models import User

    secret = "Dene3me-Parola-Sızıntı-91"
    with app.state.write_session_factory() as db:
        user = User(
            email="kontrol@example.com",
            password_hash=secret,  # kasıtlı hatalı kayıt
            role="CUSTOMER",
            full_name="Kontrol",
            must_change_password=False,
            is_active=True,
        )
        db.add(user)
        db.commit()
    assert secret.encode() in _raw_bytes(app)
    with app.state.session_factory() as db:
        planted = db.scalars(select(User).where(User.email == "kontrol@example.com")).one()
        assert not planted.password_hash.startswith("$argon2")
    caplog.set_level(logging.INFO)
    logging.getLogger("kontrol").info("parola=%s", secret)
    assert secret in "\n".join(r.getMessage() for r in caplog.records)
