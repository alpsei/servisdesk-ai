"""Yönetici katalog yönetimi: ürün/cihaz oluşturma ve pasife alma (FR-09, FR-10; TC-S-07)."""

import re

import pytest
from sqlalchemy import func, select

from app.domain.errors import DomainError, ValidationError
from app.models import CatalogEvent, DeviceModel, Product
from app.services import catalog
from app.services import service_flow as sf

DEVICE_SPECS = """ram_generation=DDR4
ram_form_factor=SO-DIMM
ram_slots_total=2
ram_soldered_gb=0
ram_max_gb=32
cfg_ram_installed_gb=0
cfg_ram_slots_free=2
ram_speeds_mts=3200"""
PRODUCT_SPECS = """ram_generation=DDR4
ram_form_factor=SO-DIMM
module_capacity_gb=16
modules_in_pack=1
speed_mts=3200"""
NEW_DEVICE = {
    "device_type": "laptop",
    "brand": "Sentetik",
    "model": "Deneme 1",
    "specs": DEVICE_SPECS,
}
NEW_PRODUCT = {
    "category": "RAM",
    "brand": "Sentetik",
    "model": "16GB DDR4 SO-DIMM",
    "price": "100,00",
    "stock": "3",
    "specs": PRODUCT_SPECS,
}
NEW_ROUTES = ("/catalog/products/new", "/catalog/devices/new")


def client_for(user, new_client, login):
    client = new_client()
    assert login(client, user.email, user.password).status_code == 303
    return client


def post(client, csrf_from, path, data, page="/catalog"):
    return client.post(path, data={"csrf_token": csrf_from(client, page), **data})


def counts(app):
    with app.state.session_factory() as db:
        return (
            db.scalar(select(func.count()).select_from(Product)),
            db.scalar(select(func.count()).select_from(DeviceModel)),
            db.scalar(select(func.count()).select_from(CatalogEvent)),
        )


def listed_codes(page):
    head = "<h2>Uygun ürünler</h2>"
    section = page.split(head, 1)[1].split("<h2>", 1)[0] if head in page else ""
    return set(re.findall(r"PRD-\d+", section))


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "FR-10", "BR-13")
@pytest.mark.level("system")
def test_admin_creates_device_and_product_blank_field_stays_uncertain_other_roles_denied(
    app, flow, make_user, new_client, login, csrf_from
):
    admin = client_for(flow.admin, new_client, login)
    # 1) yönetici ürün ve cihaz kaydeder
    assert (
        post(
            admin, csrf_from, "/catalog/devices/new", NEW_DEVICE, "/catalog/devices/new"
        ).status_code
        == 303
    )
    # 2) kritik alan (boş yuva sayısı) boş bırakılır: tahmin edilmez
    blank = {
        **NEW_DEVICE,
        "model": "Deneme 2",
        "specs": DEVICE_SPECS.replace("ram_slots_total=2", "ram_slots_total="),
    }
    assert (
        post(admin, csrf_from, "/catalog/devices/new", blank, "/catalog/devices/new").status_code
        == 303
    )
    assert (
        post(
            admin, csrf_from, "/catalog/products/new", NEW_PRODUCT, "/catalog/products/new"
        ).status_code
        == 303
    )
    with app.state.session_factory() as db:
        known, unknown = (
            db.scalars(select(DeviceModel).where(DeviceModel.code == c)).one()
            for c in ("DEV-01", "DEV-02")
        )
        assert known.specs["ram_slots_total"] == 2 and unknown.specs["ram_slots_total"] is None
        product = db.scalars(select(Product)).one()
        assert product.code == "PRD-01" and product.price_kurus == 10_000 and product.stock == 3
    # 3) alanlar sonraki aramada kullanılır; boş alan BELİRSİZ kalır
    for role_user in (flow.staff, make_user("CUSTOMER")):
        client = client_for(role_user, new_client, login)
        ok = client.get(
            "/search", params={"device": "DEV-01", "category": "RAM", "target_gb": "32"}
        ).text
        assert listed_codes(ok) == {"PRD-01"} and "200,00 TL" in ok  # 2 × 100,00 TL
        vague = client.get(
            "/search", params={"device": "DEV-02", "category": "RAM", "target_gb": "32"}
        ).text
        assert not listed_codes(vague) and "Emin değilim" in vague and "PRD-01" in vague
    assert "PRD-01" in admin.get("/catalog").text and "DEV-02" in admin.get("/catalog").text
    # 4) teknisyen ve müşteri oluşturamaz/pasife alamaz: 403, kayıt sayıları değişmez
    before = counts(app)
    for user in (flow.staff, make_user("CUSTOMER")):
        client = client_for(user, new_client, login)
        for path in NEW_ROUTES:
            assert client.get(path).status_code == 403
        denied = [
            post(client, csrf_from, "/catalog/products/new", NEW_PRODUCT, "/dashboard"),
            post(client, csrf_from, "/catalog/devices/new", NEW_DEVICE, "/dashboard"),
            post(
                client, csrf_from, "/catalog/products/PRD-01/active", {"active": "0"}, "/dashboard"
            ),
            post(
                client, csrf_from, "/catalog/devices/DEV-01/active", {"active": "0"}, "/dashboard"
            ),
        ]
        assert [r.status_code for r in denied] == [403] * 4
    assert counts(app) == before
    anonymous = new_client()
    assert all(anonymous.get(p).status_code == 303 for p in NEW_ROUTES)


@pytest.mark.supporting("TC-S-07 yan testi: yönetici ekranı yalnız yöneticide düğme gösterir")
def test_only_admin_sees_create_and_deactivate_controls(app, flow, make_user, new_client, login):
    admin = client_for(flow.admin, new_client, login)
    catalog.create_product(flow.factory, flow.admin, NEW_PRODUCT)
    page = admin.get("/catalog").text
    assert "Yeni ürün" in page and "Pasife al" in page
    for user in (flow.staff, make_user("CUSTOMER")):
        text = client_for(user, new_client, login).get("/catalog").text
        assert "Pasife al" not in text and "Yeni ürün" not in text and "Yeni cihaz" not in text


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "BR-13")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    "override",
    [
        {"price": "12,345"},
        {"price": "-1"},
        {"price": "abc"},
        {"price": ""},
        {"price": "١٢٥٠"},  # Arapça-Hint rakamlar
        {"stock": "-1"},
        {"stock": "1.5"},
        {"stock": ""},
        {"stock": "٣"},
        {"category": "UYDURMA"},
        {"brand": ""},
        {"model": "x" * 121},
        {"specs": "anahtar degeri yok"},
        {"specs": "Büyük=1"},
        {"specs": "a=1\na=2"},
    ],
)
def test_invalid_product_input_is_rejected_and_nothing_is_created(flow, override):
    before = _rows(flow)
    with pytest.raises(DomainError):
        catalog.create_product(flow.factory, flow.admin, {**NEW_PRODUCT, **override})
    assert _rows(flow) == before


def _rows(flow):
    with flow.app.state.session_factory() as db:
        return (
            db.scalar(select(func.count()).select_from(Product)),
            db.scalar(select(func.count()).select_from(CatalogEvent)),
        )


@pytest.mark.supporting("cihaz oluşturma doğrulaması")
@pytest.mark.parametrize("override", [{"device_type": "tablet"}, {"brand": " "}, {"specs": "=1"}])
def test_invalid_device_input_is_rejected(flow, override):
    with pytest.raises(ValidationError):
        catalog.create_device(flow.factory, flow.admin, {**NEW_DEVICE, **override})
    with flow.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(DeviceModel)) == 0


@pytest.mark.supporting("para kuruş tamsayı; özel alan türleri; audit içeriği")
def test_price_is_stored_as_integer_kurus_and_specs_are_typed_and_audited(flow):
    form = {**NEW_PRODUCT, "price": "2350,50", "specs": "a=12\nb=true\nc=yok\nd=\ne=NULL\nf=metin"}
    code = catalog.create_product(flow.factory, flow.admin, form)
    with flow.app.state.session_factory() as db:
        product = db.scalars(select(Product).where(Product.code == code)).one()
        assert product.price_kurus == 235_050 and isinstance(product.price_kurus, int)
        assert product.specs == {"a": 12, "b": True, "c": "yok", "d": None, "e": None, "f": "metin"}
        event = db.scalars(select(CatalogEvent)).one()
        assert (event.entity, event.code, event.action, event.user_id) == (
            "PRODUCT",
            code,
            "CREATE",
            flow.admin.id,
        )
        assert event.detail["price_kurus"] == 235_050 and event.detail["stock"] == 3


@pytest.mark.supporting("kodlar sıralı ve çakışmaz")
def test_codes_are_sequential(flow):
    codes = [catalog.create_product(flow.factory, flow.admin, NEW_PRODUCT) for _ in range(3)]
    assert codes == ["PRD-01", "PRD-02", "PRD-03"]
    assert catalog.create_device(flow.factory, flow.admin, NEW_DEVICE) == "DEV-01"


@pytest.mark.tc("TC-S-07")
@pytest.mark.req("FR-09", "BR-09")
@pytest.mark.level("integration")
def test_deactivated_product_disappears_but_history_stays_intact_and_can_be_reactivated(
    app, flow, new_client, login, csrf_from
):
    code = catalog.create_product(flow.factory, flow.admin, NEW_PRODUCT)
    catalog.create_device(flow.factory, flow.admin, NEW_DEVICE)
    record = flow.create()
    flow.to_approved(record, lines=[(code, 2)], labor=50_000, bp=1000)
    with app.state.session_factory() as db:
        old_final = sf.find_service(db, record.tracking_no).final_amount_kurus
    assert old_final == 20_000 + 50_000 - 7_000  # (200 + 500) TL, %10 indirim

    assert catalog.set_active(flow.factory, flow.admin, "PRODUCT", code, False) is True
    assert (
        catalog.set_active(flow.factory, flow.admin, "PRODUCT", code, False) is False
    )  # tekrar: değişiklik yok
    with app.state.session_factory() as db:
        row = db.scalars(select(Product).where(Product.code == code)).one()
        assert row.is_active is False  # satır silinmedi
        assert code not in {p.code for p in catalog.list_products(db, flow.admin)}
        search = catalog.search_hardware(
            db,
            flow.admin,
            device_code="DEV-01",
            category="RAM",
            budget_text="",
            target_gb_text="32",
            mode="add",
            in_stock_only=False,
        )
        assert not search.listed and not search.uncertain
        # geçmiş teklif tutarı ve servis kaydı bozulmadı
        assert sf.find_service(db, record.tracking_no).final_amount_kurus == old_final
    # yeni teklifte pasif ürün kullanılamaz
    other = flow.create()
    sf.start_diagnosis(flow.factory, flow.staff, other.tracking_no)
    with pytest.raises(ValidationError, match="bulunamadı"):
        sf.create_quote(flow.factory, flow.staff, other.tracking_no, [(code, 1)], 0, 0)
    # eski kayıt ekranları hâlâ açılır
    staff = client_for(flow.staff, new_client, login)
    assert staff.get(f"/services/{record.tracking_no}").status_code == 200
    assert code in staff.get(f"/services/{record.tracking_no}").text
    # yönetici pasif listeden yeniden etkinleştirir
    admin = client_for(flow.admin, new_client, login)
    assert (
        code in admin.get("/catalog").text and "Yeniden etkinleştir" in admin.get("/catalog").text
    )
    assert (
        post(admin, csrf_from, f"/catalog/products/{code}/active", {"active": "1"}).status_code
        == 303
    )
    with app.state.session_factory() as db:
        assert code in {p.code for p in catalog.list_products(db, flow.admin)}
        actions = [e.action for e in db.scalars(select(CatalogEvent).order_by(CatalogEvent.id))]
    assert actions == ["CREATE", "CREATE", "DEACTIVATE", "REACTIVATE"]


@pytest.mark.supporting("pasif cihaz arama, karşılaştırma ve AI'da görünmez; satır silinmez")
def test_deactivated_device_is_hidden_from_lists_and_search(app, flow):
    catalog.create_device(flow.factory, flow.admin, NEW_DEVICE)
    catalog.create_product(flow.factory, flow.admin, NEW_PRODUCT)
    catalog.set_active(flow.factory, flow.admin, "DEVICE", "DEV-01", False)
    with app.state.session_factory() as db:
        assert db.scalars(select(DeviceModel)).one().is_active is False
        assert catalog.list_devices(db, flow.admin) == []
        assert catalog.get_device(db, "DEV-01") is None
        assert catalog.resolve_device(db, "Sentetik Deneme 1") is None
        result = catalog.search_hardware(
            db,
            flow.admin,
            device_code="DEV-01",
            category="RAM",
            budget_text="",
            target_gb_text="32",
            mode="add",
            in_stock_only=False,
        )
        assert result.device is None and not result.listed


@pytest.mark.supporting("yetkisiz servis çağrıları 403 (servis katmanı)")
def test_service_layer_rejects_non_admin_actors(flow, make_user):
    from app.models import User
    from app.services.errors import ForbiddenError

    customer_id = make_user("CUSTOMER").id  # okuma anlık görüntüsünden önce oluşturulur
    with flow.app.state.session_factory() as db:
        tech = db.get(User, flow.staff.id)
        customer = db.get(User, customer_id)
    for actor in (tech, customer):
        for call in (
            lambda a=actor: catalog.create_product(flow.factory, a, NEW_PRODUCT),
            lambda a=actor: catalog.create_device(flow.factory, a, NEW_DEVICE),
            lambda a=actor: catalog.set_active(flow.factory, a, "PRODUCT", "PRD-01", False),
        ):
            with pytest.raises(ForbiddenError):
                call()
    assert _rows(flow) == (0, 0)


@pytest.mark.supporting("eski veritabanına is_active sütunu eklenir (ensure_schema)")
def test_ensure_schema_adds_missing_device_column_to_an_old_database(tmp_path):
    from sqlalchemy import text

    from app.db import ensure_schema, make_engine

    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE device_models (id INTEGER PRIMARY KEY, code VARCHAR, device_type VARCHAR,"
            " brand VARCHAR, model VARCHAR, model_code VARCHAR, specs JSON, source_url VARCHAR,"
            " source_url_2 VARCHAR, crosscheck_url VARCHAR, accessed_on VARCHAR, notes TEXT)"
        )
        conn.exec_driver_sql(
            "INSERT INTO device_models (code, device_type, brand, model, source_url)"
            " VALUES ('DEV-01', 'laptop', 'M', 'X', 'u')"
        )
    ensure_schema(engine)
    ensure_schema(engine)  # ikinci çağrı zararsız
    with engine.connect() as conn:
        assert conn.execute(text("SELECT is_active FROM device_models")).scalar() == 1
