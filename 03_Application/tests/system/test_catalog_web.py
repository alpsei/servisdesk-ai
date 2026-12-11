"""Katalog ekranları, yönetici fiyat/stok güncelleme ve donanım arama (HTTP, seed'li uygulama)."""

import pytest
from sqlalchemy import func, select

from app.models import CatalogAudit, Product

PRICE_LINK = "/catalog/products/"


def product_row(app, code="PRD-01"):
    with app.state.session_factory() as db:
        p = db.scalars(select(Product).where(Product.code == code)).one()
        return p.price_kurus, p.stock


def audit_count(app):
    with app.state.session_factory() as db:
        return db.scalar(select(func.count()).select_from(CatalogAudit))


def post_update(client, csrf_from, code, price="", stock="", page=None):
    page = page or f"/catalog/products/{code}"
    return client.post(
        f"/catalog/products/{code}",
        data={"csrf_token": csrf_from(client, page), "price": price, "stock": stock},
    )


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "FR-10")
@pytest.mark.level("system")
@pytest.mark.partial(
    "yalnız fiyat/stok güncelleme; ürün/cihaz oluşturma, silme ve boş alan → belirsiz adımları yok"
)
def test_admin_updates_price_and_stock_with_audit_and_formatted_display(
    app, seeded_session, csrf_from
):
    admin = seeded_session("ADMIN")
    page = admin.get("/catalog/products/PRD-01")
    assert page.status_code == 200 and "2.500,00 TL" in page.text
    response = post_update(admin, csrf_from, "PRD-01", "2600,50", "9")
    assert response.status_code == 303
    assert product_row(app) == (260_050, 9)  # tamsayı kuruş
    shown = admin.get("/catalog/products/PRD-01").text
    assert "2.600,50 TL" in shown and "fiyat 2.500,00 TL → 2.600,50 TL" in shown and "stok" in shown
    assert audit_count(app) == 2
    with app.state.session_factory() as db:
        assert {a.user_id for a in db.scalars(select(CatalogAudit))} != set()
    assert "2.600,50 TL" in admin.get("/catalog?q=PRD-01").text


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "NFR-03")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız yetki adımı (fiyat/stok güncelleme reddi)")
@pytest.mark.parametrize("role,index", [("TECHNICIAN", 1), ("CUSTOMER", 2)])
def test_non_admin_cannot_open_or_update_stock_and_nothing_changes(
    app, seeded_session, csrf_from, role, index
):
    client = seeded_session(role, index)
    before = product_row(app)
    assert client.get("/catalog/products/PRD-01").status_code == 403
    csrf = csrf_from(client, "/catalog")  # kendi sayfasından geçerli belirteç alır
    forged = client.post(
        "/catalog/products/PRD-01", data={"csrf_token": csrf, "price": "1", "stock": "999"}
    )
    assert forged.status_code == 403
    assert product_row(app) == before and audit_count(app) == 0


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "NFR-03")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız yetki adımı: oturumsuz erişim")
def test_anonymous_user_is_sent_to_login_and_cannot_update(app, seeded, new_client):
    anon = new_client()
    for path in ("/catalog", "/search", "/catalog/products/PRD-01"):
        r = anon.get(path)
        assert r.status_code == 303 and r.headers["location"] == "/login"
    r = anon.post("/catalog/products/PRD-01", data={"price": "1", "stock": "1"})
    assert r.status_code in (303, 403) and product_row(app)[1] != 1


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız yetki/CSRF adımı")
def test_update_without_csrf_token_is_rejected(app, seeded_session):
    admin = seeded_session("ADMIN")
    before = product_row(app)
    assert (
        admin.post("/catalog/products/PRD-01", data={"price": "1", "stock": "1"}).status_code == 403
    )
    assert product_row(app) == before


@pytest.mark.tc("TC-S-13")
@pytest.mark.req("FR-20", "BR-02", "BR-07")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız katalog fiyat/stok girdileri")
@pytest.mark.parametrize(
    "price,stock",
    [
        ("-5", ""),
        ("12,345", ""),
        ("abc", ""),
        ("1.250,50", ""),
        ("", "-1"),
        ("", "1.5"),
        ("", "abc"),
        ("", ""),
        ("99999999999", ""),
        ("", "9999999"),
    ],
)
def test_invalid_price_or_stock_gives_explanatory_error_and_changes_nothing(
    app, seeded_session, csrf_from, price, stock
):
    admin = seeded_session("ADMIN")
    before = product_row(app)
    response = post_update(admin, csrf_from, "PRD-01", price, stock)
    assert response.status_code == 400 and 'role="alert"' in response.text
    assert product_row(app) == before and audit_count(app) == 0


@pytest.mark.tc("TC-S-13")
@pytest.mark.req("FR-20")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız katalog girdileri")
def test_update_of_unknown_product_is_404_and_valid_field_not_applied_when_other_invalid(
    app, seeded_session, csrf_from
):
    admin = seeded_session("ADMIN")
    assert admin.get("/catalog/products/PRD-99").status_code == 404
    before = product_row(app)
    response = post_update(admin, csrf_from, "PRD-01", "3000", "-1")  # fiyat geçerli, stok geçersiz
    assert response.status_code == 400 and product_row(app) == before  # kısmi güncelleme yok


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "NFR-03")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız arayüz yetki adımı")
def test_customer_catalog_page_shows_no_management_controls(seeded_session):
    customer = seeded_session("CUSTOMER", 2)
    page = customer.get("/catalog")
    assert page.status_code == 200 and "PRD-01" in page.text and "DEV-01" in page.text
    assert (
        PRICE_LINK not in page.text
        and "Fiyat/stok" not in page.text
        and '<form class="card' not in page.text
    )
    for role, index in (("TECHNICIAN", 1),):
        assert PRICE_LINK not in seeded_session(role, index).get("/catalog").text
    assert PRICE_LINK in seeded_session("ADMIN").get("/catalog").text


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-13", "FR-14", "BR-10", "BR-13")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız manuel arama (kural tabanlı); AI yolu ve 'ürün yok' senaryosu yok")
def test_search_page_shows_budget_stock_uncertain_and_incompatible_with_reasons(seeded_session):
    customer = seeded_session("CUSTOMER", 2)
    base = "/search?device=DEV-01&category=RAM&target_gb=32"
    page = customer.get(base + "&budget=5000").text
    assert "PRD-01" in page and "4.900,00 TL" in page and "5.000,00 TL" in page
    assert "Bütçeyi aşıyor" in page and "5.001,00 TL" in page  # PRD-03 neden ile elenir
    stock = customer.get(base + "&in_stock=1").text
    assert "Stok yetersiz" in stock and "stokta 1 adet var" in stock
    assert "Uyumsuz" in page and "DDR5" in page  # uyumsuz ürün nedeniyle gösterilir
    unsure = customer.get("/search?device=DEV-10&category=RAM&target_gb=16").text
    assert "Emin değilim" in unsure and "Eksik veri" in unsure and "Uygun ürünler" not in unsure
    assert "yapay zekâ karar vermez" in unsure


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-13", "AC-09.2")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız manuel arama (kural tabanlı)")
def test_search_gpu_incompatible_device_lists_nothing_as_suitable(seeded_session):
    page = seeded_session("TECHNICIAN").get("/search?device=DEV-08&category=GPU").text
    assert "Uygun ürünler" not in page and "Uyumsuz" in page
    assert "Güç kaynağı" in page or "PSU" in page or "konnektör" in page.lower()


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-13", "FR-20")
@pytest.mark.level("system")
@pytest.mark.partial("yalnız manuel arama girdi doğrulaması")
def test_search_invalid_input_gives_400_with_message(seeded_session):
    client = seeded_session("TECHNICIAN")
    for query in (
        "device=DEV-01&category=RAM",
        "device=DEV-01&category=RAM&target_gb=-4",
        "device=DEV-01&category=GPU&budget=abc",
        "device=DEV-01&category=HDD",
    ):
        response = client.get("/search?" + query)
        assert response.status_code == 400 and 'role="alert"' in response.text


@pytest.mark.tc("TC-S-10")
@pytest.mark.req("FR-16")
@pytest.mark.level("system")
@pytest.mark.partial("seed verisiyle ≥3 / <3 / yok; yetkisiz erişim adımı başka testte")
def test_seeded_history_analysis_three_two_zero_records(seeded_session):
    """Q-20/21/22: tam 3 kayıt → 1.500,00 TL, 2 gün; 2 kayıt → yetersiz; 0 kayıt → yetersiz."""
    tech = seeded_session("TECHNICIAN")
    three = tech.get("/history-analysis?category=EKRAN_KARTI_GOSTERIM").text
    assert "3 benzer kayıt" in three and "1.500,00 TL" in three and "2,0 gün" in three
    assert three.count("SRV-") >= 3  # kaynak kayıtlar gösterilir
    two = tech.get("/history-analysis?category=GUC_PSU").text
    assert (
        "Yetersiz veri" in two
        and "Bulunan: 2" in two
        and "TL" not in two.split("Yetersiz veri")[1][:200]
    )
    zero = tech.get("/history-analysis?category=SOGUTMA").text
    assert "Yetersiz veri" in zero and "Bulunan: 0" in zero


@pytest.mark.tc("TC-S-01")
@pytest.mark.req("FR-01", "NFR-03")
@pytest.mark.level("system")
@pytest.mark.partial(
    "yalnız seed hesaplarıyla giriş; yanlış parola ve parolasız erişim adımları başka testte"
)
def test_seeded_accounts_can_login_and_first_customer_must_change_password(
    seeded, seeded_session, new_client, login
):
    for role in ("ADMIN", "TECHNICIAN"):
        assert seeded_session(role).get("/dashboard").status_code == 200
    cred = seeded.credential("CUSTOMER", 1)
    client = new_client()
    response = login(client, cred.email, cred.password)
    assert response.status_code == 303 and response.headers["location"] == "/password/change"
