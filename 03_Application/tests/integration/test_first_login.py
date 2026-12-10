"""TC-I-02: CLI ile hesap → geçici parola → ilk giriş → parola değişimi → eski parola geçersiz."""

import io
import re

import pytest
from sqlalchemy import select

from app.cli import main as cli_main
from app.models import User

_PASSWORD_LINE = re.compile(r"Geçici parola.*:\s*(\S+)\s*$", re.MULTILINE)


def run_cli(config, monkeypatch, *argv):
    """CLI'yi çalıştırır; (çıkış kodu, ekran çıktısı) döner. Parola yalnız bellekte okunur."""
    monkeypatch.setenv("DATABASE_URL", config.database_url)
    out = io.StringIO()
    code = cli_main(["create-user", *argv], out=out)
    return code, out.getvalue()


@pytest.mark.tc("TC-I-02")
@pytest.mark.req("FR-01", "NFR-02")
@pytest.mark.level("integration")
def test_cli_temp_password_first_login_and_change(
    app, config, monkeypatch, new_client, login, csrf_from
):
    email = "yeni.teknisyen@example.com"

    # 0) CLI: hesap oluşturur, geçici parolayı ekrana yalnız bir kez yazar
    code, screen = run_cli(
        config, monkeypatch, "--role", "TECHNICIAN", "--email", email, "--name", "Yeni Teknisyen"
    )
    assert code == 0
    found = _PASSWORD_LINE.search(screen)
    assert found, "CLI geçici parolayı ekrana yazmadı"
    temp_password = found.group(1)
    assert screen.count(temp_password) == 1

    with app.state.session_factory() as db:
        user = db.scalars(select(User).where(User.email == email)).one()
        assert user.role == "TECHNICIAN" and user.must_change_password is True
        assert user.password_hash.startswith("$argon2id$")
        assert temp_password not in user.password_hash

    # 0b) aynı e-posta ikinci kez oluşturulamaz; ekrana yeni parola yazılmaz
    code, screen = run_cli(
        config, monkeypatch, "--role", "ADMIN", "--email", email, "--name", "Kopya"
    )
    assert code != 0 and not _PASSWORD_LINE.search(screen)

    # 1) geçici parolayla giriş: parola değiştirmeye yönlendirilir (AC-01.1)
    client = new_client()
    response = login(client, email, temp_password)
    assert response.status_code == 303 and response.headers["location"] == "/password/change"

    # 2) parola değişmeden korumalı ekran engellenir (AC-01.2)
    blocked = client.get("/dashboard")
    assert blocked.status_code == 303 and blocked.headers["location"] == "/password/change"

    # 3) yeni parola belirlenir; korumalı ekranlar açılır
    new_password = "Yeni-parola-2026-x"  # sentetik, yalnız bu testte
    token = csrf_from(client, "/password/change")
    changed = client.post(
        "/password/change",
        data={
            "current_password": temp_password,
            "new_password": new_password,
            "new_password_again": new_password,
            "csrf_token": token,
        },
    )
    assert changed.status_code == 303 and changed.headers["location"] == "/dashboard"
    assert client.get("/dashboard").status_code == 200

    with app.state.session_factory() as db:
        user = db.scalars(select(User).where(User.email == email)).one()
        assert user.must_change_password is False
        assert user.password_hash.startswith("$argon2id$")

    # 4) geçici parola artık geçersiz: giriş reddedilir (AC-01.3)
    other = new_client()
    refused = login(other, email, temp_password)
    assert refused.status_code == 401
    assert other.get("/dashboard").status_code == 303

    # 5) yeni parola geçerli
    ok = login(new_client(), email, new_password)
    assert ok.status_code == 303 and ok.headers["location"] == "/dashboard"
