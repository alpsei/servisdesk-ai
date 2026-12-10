"""TC-S-01: üç rol girişi, yönlendirme, yanlış parola, parola değişmeden korumalı işlem."""

import pytest
from fastapi import Depends

from app.security import require_role

ROLES = ["ADMIN", "TECHNICIAN", "CUSTOMER"]


@pytest.mark.tc("TC-S-01")
@pytest.mark.req("FR-01", "NFR-03")
@pytest.mark.level("system")
def test_roles_login_redirects_wrong_password_and_password_gate(
    app, new_client, make_user, login, csrf_from
):
    # 1) üç rol giriş yapar ve kendi panelini görür
    users = {}
    for role in ROLES:
        users[role] = make_user(role)
        client = new_client()
        response = login(client, users[role].email, users[role].password)
        assert response.status_code == 303 and response.headers["location"] == "/dashboard"
        dashboard = client.get("/dashboard")
        assert dashboard.status_code == 200
        assert f'data-role="{role}"' in dashboard.text

    # 2) yanlış parola ve bilinmeyen e-posta aynı genel mesajla reddedilir; oturum açılmaz
    for email, password in [(users["ADMIN"].email, "yanlis-parola"), ("yok@example.com", "x")]:
        client = new_client()
        response = login(client, email, password)
        assert response.status_code == 401
        assert "E-posta veya parola hatalı" in response.text
        assert client.get("/dashboard").headers["location"] == "/login"

    # 3) oturumsuz kullanıcı korumalı sayfadan girişe yönlendirilir
    assert new_client().get("/dashboard").headers["location"] == "/login"

    # 4) parolasını değiştirmemiş kullanıcı: korumalı işlem engellenir, çıkış serbesttir
    fresh = make_user("CUSTOMER", must_change=True)
    client = new_client()
    response = login(client, fresh.email, fresh.password)
    assert response.headers["location"] == "/password/change"
    assert client.get("/dashboard").headers["location"] == "/password/change"
    assert client.get("/password/change").status_code == 200
    token = csrf_from(client, "/password/change")
    out = client.post("/logout", data={"csrf_token": token})
    assert out.status_code == 303 and out.headers["location"] == "/login"

    # 5) rol kontrolü: yalnız yönetici (deneme için eklenen geçici rota)
    @app.get("/_test/admin-only")
    def admin_only(_user=Depends(require_role("ADMIN"))):
        return {"ok": True}

    for role, expected in [("ADMIN", 200), ("TECHNICIAN", 403), ("CUSTOMER", 403)]:
        client = new_client()
        login(client, users[role].email, users[role].password)
        assert client.get("/_test/admin-only").status_code == expected

    # 6) CSRF belirteci olmadan giriş formu reddedilir
    forged = new_client().post(
        "/login", data={"email": users["ADMIN"].email, "password": users["ADMIN"].password}
    )
    assert forged.status_code == 403
