"""TC-I-01, 03, 04, 07, 10: servis katmanı + gerçek SQLite (sentetik veri)."""

import contextlib
import threading

import pytest
from sqlalchemy import select

from app.config import Config
from app.domain.errors import StockError, TransitionError, ValidationError
from app.main import create_app
from app.models import Product, Quote, ServicePart, ServiceRequest, StatusHistory, User
from app.services import hooks
from app.services import service_flow as sf
from app.services.errors import ForbiddenError
from app.services.queries import get_service_detail, list_my_services

SIX = "2.000,00"  # yalnız okunabilirlik için; hesap kuruş tamsayıyla yapılır


@pytest.mark.tc("TC-I-01")
@pytest.mark.req("FR-02", "FR-03", "FR-20")
@pytest.mark.level("integration")
def test_request_creation_is_one_transaction_and_failures_leave_nothing(flow):
    before = flow.counts()

    # 1-2) geçerli kayıt: hesap + takip no + RECEIVED + ilk durum satırı birlikte oluşur
    record = flow.create()
    after = flow.counts()
    assert after["users"] == before["users"] + 1 and after["customers"] == before["customers"] + 1
    assert after["service_requests"] == before["service_requests"] + 1
    assert after["status_history"] == before["status_history"] + 1
    assert (
        record.tracking_no.startswith("SRV-") and flow.status_of(record.tracking_no) == "RECEIVED"
    )
    assert record.temp_password and record.customer.must_change_password is True
    assert record.customer.password_hash.startswith("$argon2id$")
    assert record.temp_password not in record.customer.password_hash

    # 3) 9 karakterlik açıklama: açıklayıcı hata, hiçbir tabloda yeni satır yok
    snapshot = flow.counts()
    with pytest.raises(ValidationError, match="10-500"):
        flow.create(fault="Açılmıyor")
    assert flow.counts() == snapshot

    # 4) hata enjeksiyonu: hesap yazıldıktan sonra istisna → hesap dahil her şey geri alınır
    def explode(name):
        if name == "create_request.after_customer":
            raise RuntimeError("enjekte edilen hata")

    hooks.injector = explode
    with pytest.raises(RuntimeError):
        flow.create()
    hooks.injector = None
    assert flow.counts() == snapshot

    # mevcut müşteri e-postası yeniden kullanılır, yeni hesap/parola üretilmez
    again = flow.create(email=record.email)
    assert again.temp_password is None and again.tracking_no != record.tracking_no
    assert (
        flow.counts()["users"] == snapshot["users"]
        and flow.counts()["customers"] == snapshot["customers"]
    )


@pytest.mark.tc("TC-I-03")
@pytest.mark.req("FR-06", "FR-07")
@pytest.mark.level("integration")
def test_quote_then_customer_approval_persists_amount_and_enforces_ownership(flow):
    code = flow.product("PRD-T1", price_kurus=75_000)
    record = flow.create()
    other = flow.create()  # başka müşteri
    sf.start_diagnosis(flow.factory, flow.staff, record.tracking_no)

    # 1) 2 × 750 TL + 500 TL işçilik, %10 → 180.000 kr; kaydedince AWAITING_APPROVAL
    totals = sf.create_quote(
        flow.factory, flow.staff, record.tracking_no, [(code, 2)], 50_000, 1000, submit=True
    )
    assert totals.final_kurus == 180_000
    assert flow.status_of(record.tracking_no) == "AWAITING_APPROVAL"

    # başkası onaylayamaz (sahiplik), personel de onaylayamaz; durum değişmez
    with pytest.raises(ForbiddenError):
        sf.customer_approve(flow.factory, other.customer, record.tracking_no)
    with pytest.raises(ForbiddenError):
        sf.customer_approve(flow.factory, flow.staff, record.tracking_no)
    assert flow.status_of(record.tracking_no) == "AWAITING_APPROVAL"

    # 1b) ret yolu (ADR-10): başka müşteri/personel reddedemez; sahibi reddedince kayıt kapanır
    rejected = flow.to_awaiting(flow.create(), [(code, 2)])
    with pytest.raises(ForbiddenError):
        sf.customer_reject(flow.factory, other.customer, rejected.tracking_no, "izinsiz")
    with pytest.raises(ForbiddenError):
        sf.customer_reject(flow.factory, flow.staff, rejected.tracking_no)
    with pytest.raises(ValidationError, match="500"):
        sf.customer_reject(flow.factory, rejected.customer, rejected.tracking_no, "x" * 501)
    assert flow.status_of(rejected.tracking_no) == "AWAITING_APPROVAL"
    sf.customer_reject(flow.factory, rejected.customer, rejected.tracking_no, "  Çok pahalı ")
    assert flow.status_of(rejected.tracking_no) == "RETURNED_UNREPAIRED"
    with flow.app.state.session_factory() as db:
        closed = sf.find_service(db, rejected.tracking_no)
        assert closed.return_reason == "Müşteri reddetti: Çok pahalı"
        assert closed.completed_at and closed.final_amount_kurus is None  # gelir 0
        assert (
            db.scalars(select(Quote).where(Quote.service_id == closed.id)).one().status
            == "REJECTED"
        )
        last = db.scalars(
            select(StatusHistory)
            .where(StatusHistory.service_id == closed.id)
            .order_by(StatusHistory.id.desc())
        ).first()
        assert (
            last.note == "Müşteri reddetti: Çok pahalı"
            and last.actor_user_id == rejected.customer.id
        )
    for again in (sf.customer_reject, sf.customer_approve):  # kapalı kayıt: ikinci karar yok
        with pytest.raises(TransitionError):
            again(flow.factory, rejected.customer, rejected.tracking_no)
    # gerekçesiz ret de geçerli: kayıt yine otomatik "Müşteri reddetti" taşır
    bare = flow.to_awaiting(flow.create(), [(code, 1)])
    sf.customer_reject(flow.factory, bare.customer, bare.tracking_no)
    with flow.app.state.session_factory() as db:
        assert sf.find_service(db, bare.tracking_no).return_reason == "Müşteri reddetti"

    # 2) müşteri kendi teklifini onaylar; çift onay tek karar olarak kalır
    sf.customer_approve(flow.factory, record.customer, record.tracking_no)
    with pytest.raises(TransitionError):
        sf.customer_approve(flow.factory, record.customer, record.tracking_no)
    assert flow.status_of(record.tracking_no) == "APPROVED"

    # 3) ürün fiyatı sonradan değişse de teklif tutarı değişmez
    with flow.app.state.session_factory() as db:
        db.scalars(select(Product).where(Product.code == code)).one().price_kurus = 99_999
        db.commit()
    with flow.app.state.session_factory() as db:
        detail = get_service_detail(db, record.customer, record.tracking_no)
    assert detail.service.final_amount_kurus == 180_000
    assert detail.quote.final_kurus == 180_000 and detail.quote.status == "APPROVED"
    assert detail.quote_lines[0].unit_price_kurus == 75_000
    with flow.app.state.session_factory() as db:
        decided = db.scalars(select(Quote).where(Quote.status == "APPROVED")).all()
        assert len(decided) == 1  # tek karar kaydı (reddedilenler REJECTED)

    # onay denetim satırı: kim, ne zaman, eski → yeni durum
    last = detail.history[-1]
    assert (last.from_status, last.to_status) == ("AWAITING_APPROVAL", "APPROVED")
    assert last.actor_user_id == record.customer.id and last.at


@pytest.mark.tc("TC-I-04")
@pytest.mark.req("FR-09", "FR-20", "BR-07")
@pytest.mark.level("integration")
def test_part_use_is_atomic_stock_never_negative_and_race_is_safe(flow):
    plenty = flow.product("PRD-T5", stock=5)
    scarce = flow.product("PRD-T6", stock=1)
    record = flow.to_approved(flow.create())

    def stock(code):
        with flow.app.state.session_factory() as db:
            return db.scalars(select(Product.stock).where(Product.code == code)).one()

    def part_rows():
        with flow.app.state.session_factory() as db:
            return len(db.scalars(select(ServicePart)).all())

    # 1) stok 5 → 2 adet kullanım: stok 3, parça kaydı servise bağlı
    assert sf.use_part(flow.factory, flow.staff, record.tracking_no, plenty, 2) == 3
    assert stock(plenty) == 3 and part_rows() == 1

    # 2) stoğu 1 olan üründen 2 adet: red, stok ve kayıt değişmez
    with pytest.raises(StockError, match="Yetersiz stok"):
        sf.use_part(flow.factory, flow.staff, record.tracking_no, scarce, 2)
    assert stock(scarce) == 1 and part_rows() == 1

    # 3) stok düştükten sonra hata: stok ve parça kaydı birlikte geri alınır
    def explode(name):
        if name == "use_part.after_stock":
            raise RuntimeError("enjekte edilen hata")

    hooks.injector = explode
    with pytest.raises(RuntimeError):
        sf.use_part(flow.factory, flow.staff, record.tracking_no, plenty, 1)
    hooks.injector = None
    assert stock(plenty) == 3 and part_rows() == 1

    # 4) yarış: tek stok için iki eşzamanlı istek; yalnız biri başarılı, stok 0 (negatif değil)
    sf.start_repair(flow.factory, flow.staff, record.tracking_no)
    outcomes = []
    barrier = threading.Barrier(2)

    def meet(name):
        """İki istek de stoğu okuduktan sonra yazsın diye buluşturur (kilit varsa 2. gelemez)."""
        if name == "use_part.loaded":
            with contextlib.suppress(threading.BrokenBarrierError):
                barrier.wait(timeout=1)

    def grab():
        try:
            sf.use_part(flow.factory, flow.staff, record.tracking_no, scarce, 1)
            outcomes.append("ok")
        except StockError:
            outcomes.append("stock")
        except Exception as exc:  # noqa: BLE001 - beklenmeyen hatayı testte görünür kılar
            outcomes.append(f"hata: {exc!r}")

    hooks.injector = meet
    threads = [threading.Thread(target=grab) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    hooks.injector = None
    assert sorted(outcomes) == ["ok", "stock"]
    assert stock(scarce) == 0 and part_rows() == 2

    # 5) READY durumunda kullanım reddedilir
    sf.mark_ready(flow.factory, flow.staff, record.tracking_no)
    with pytest.raises(TransitionError, match="Parça yalnız"):
        sf.use_part(flow.factory, flow.staff, record.tracking_no, plenty, 1)
    assert stock(plenty) == 3


@pytest.mark.tc("TC-I-07")
@pytest.mark.req("NFR-04")
@pytest.mark.level("integration")
def test_records_survive_reopening_the_database_file(flow, config):
    record = flow.to_approved(flow.create())  # APPROVED, teklif 500,00 TL işçilik %10 → 45.000 kr
    flow.app.state.engine.dispose()  # bağlantıları kapat

    reopened = create_app(Config(config.app_env, config.secret_key, config.database_url))
    with reopened.state.session_factory() as db:
        service = db.scalars(
            select(ServiceRequest).where(ServiceRequest.tracking_no == record.tracking_no)
        ).one()
        assert service.status == "APPROVED" and service.final_amount_kurus == 45_000
        history = db.scalars(
            select(StatusHistory)
            .where(StatusHistory.service_id == service.id)
            .order_by(StatusHistory.id)
        ).all()
        assert [h.to_status for h in history] == [
            "RECEIVED",
            "DIAGNOSING",
            "AWAITING_APPROVAL",
            "APPROVED",
        ]
        assert db.scalars(select(Quote.final_kurus)).one() == 45_000
        assert db.scalars(select(User).where(User.email == record.email)).one()


@pytest.mark.tc("TC-I-10")
@pytest.mark.req("FR-17", "BR-08")
@pytest.mark.level("integration")
def test_ownership_filter_is_applied_in_the_data_access_layer(flow):
    a1 = flow.create()
    a2 = flow.create(email=a1.email)  # aynı müşteri, ikinci servis
    b = flow.create()

    with flow.app.state.session_factory() as db:
        mine = {s.tracking_no for s in list_my_services(db, a1.customer)}
        assert mine == {a1.tracking_no, a2.tracking_no}
        assert {s.tracking_no for s in list_my_services(db, b.customer)} == {b.tracking_no}
        with pytest.raises(ForbiddenError):
            get_service_detail(db, a1.customer, b.tracking_no)
        assert (
            get_service_detail(db, flow.staff, b.tracking_no).service.tracking_no == b.tracking_no
        )
        with pytest.raises(ForbiddenError):
            list_my_services(db, flow.staff)  # personel için "benim servislerim" yok


@pytest.mark.supporting(
    "ADR-17: benzer arıza = aynı kategori (+cihaz türü); kategorisiz kayıt girmez"
)
def test_similar_fault_analysis_ignores_uncategorized_and_other_category_records(flow):
    from app.services.stats import analyze_similar_faults

    flow.history_row("RAM_BELLEK", 100_000, 1)
    flow.history_row("RAM_BELLEK", 200_000, 2)
    flow.history_row("RAM_BELLEK", 300_000, 3, device_type="desktop")
    flow.history_row(None, 900_000, 4)  # kategorisiz: analize girmez
    flow.history_row("DEPOLAMA", 800_000, 5)  # başka kategori
    with flow.app.state.session_factory() as db:
        staff = db.get(User, flow.staff.id)
        both = analyze_similar_faults(db, staff, "RAM_BELLEK")
        laptop = analyze_similar_faults(db, staff, "RAM_BELLEK", "laptop")
    assert both.stats.usable_count == 3 and len(both.stats.source_ids) == 3
    assert laptop.stats.usable_count == 2 and not laptop.stats.sufficient  # 3 altı: sayı yok
