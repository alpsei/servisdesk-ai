"""TC-S-03, TC-S-05 (kısmi), TC-S-10, TC-S-12: atama, istatistik ve geçmiş analizi (HTTP)."""

import re

import pytest
from sqlalchemy import func, select

from app.models import ServiceRequest, StatusHistory, User
from app.services import hooks
from app.services import service_flow as sf
from app.services.errors import ForbiddenError

SECRET = re.compile(r'class="secret">([^<]+)<')


def session_as(client, login, user):
    assert login(client, user.email, user.password).status_code == 303
    return client


def customer_session(flow, record, new_client, login):
    password = flow.activate(record)
    client = new_client()
    assert login(client, record.email, password).status_code == 303
    return client


def post(client, csrf_from, path, data=None, page="/dashboard"):
    return client.post(path, data={"csrf_token": csrf_from(client, page), **(data or {})})


def assigned_to(flow, tracking_no):
    with flow.app.state.session_factory() as db:
        return db.scalar(
            select(ServiceRequest.assigned_technician_id).where(
                ServiceRequest.tracking_no == tracking_no
            )
        )


def history_rows(flow, tracking_no):
    with flow.app.state.session_factory() as db:
        service_id = db.scalar(
            select(ServiceRequest.id).where(ServiceRequest.tracking_no == tracking_no)
        )
        return list(
            db.scalars(
                select(StatusHistory).where(StatusHistory.service_id == service_id).order_by("id")
            )
        )


@pytest.mark.tc("TC-S-03")
@pytest.mark.req("FR-04", "FR-19", "NFR-03")
@pytest.mark.level("system")
def test_admin_creates_technician_and_assigns_customer_and_technician_are_refused(
    flow, new_client, login, csrf_from
):
    admin = session_as(new_client(), login, flow.admin)
    record = flow.create()
    no = record.tracking_no
    users_before = flow.counts()["users"]

    # 1) yönetici teknisyen hesabı oluşturur: parola bir kez gösterilir, veritabanında yalnız hash
    made = post(
        admin, csrf_from, "/admin/staff", {"email": "Usta@Example.com", "full_name": "Usta Kaya"}
    )
    assert made.status_code == 200 and made.headers["cache-control"] == "no-store"
    temp = SECRET.search(made.text).group(1)
    tech = flow.user_by_email("usta@example.com")
    assert (
        tech.role == "TECHNICIAN" and tech.must_change_password and temp not in tech.password_hash
    )
    assert temp not in admin.get("/admin/staff").text  # ikinci açılışta parola yok
    assert login(new_client(), "usta@example.com", temp).headers["location"] == "/password/change"
    for bad in (
        {"email": "usta@example.com", "full_name": "Aynı"},
        {"email": "x", "full_name": "A"},
        {"email": "a@b.co", "full_name": " "},
    ):
        assert post(admin, csrf_from, "/admin/staff", bad).status_code == 400
    assert flow.counts()["users"] == users_before + 1

    # 2) atama: kaydedilir, denetim satırı kim/ne zaman/eski→yeni taşır, durum değişmez
    assert assigned_to(flow, no) is None
    ok = post(admin, csrf_from, f"/services/{no}/assign", {"technician": "usta@example.com"})
    assert ok.status_code == 303 and assigned_to(flow, no) == tech.id
    last = history_rows(flow, no)[-1]
    assert last.from_status == last.to_status == "RECEIVED" and last.actor_user_id == flow.admin.id
    assert last.note == "Atama: atanmamış → Usta Kaya" and last.at
    assert "Usta Kaya" in admin.get(f"/services/{no}").text
    assert flow.status_of(no) == "RECEIVED"

    # yeniden atama eski → yeni olarak izlenir; aynı kişiye tekrar atama reddedilir
    other = flow.staff
    assert (
        post(admin, csrf_from, f"/services/{no}/assign", {"technician": other.email}).status_code
        == 303
    )
    assert history_rows(flow, no)[-1].note.startswith("Atama: Usta Kaya → ")
    rows = len(history_rows(flow, no))
    again = post(admin, csrf_from, f"/services/{no}/assign", {"technician": other.email})
    assert again.status_code == 400 and len(history_rows(flow, no)) == rows

    # yalnız aktif teknisyen: yönetici, müşteri e-postası ve bilinmeyen adres reddedilir
    for target in (flow.admin.email, record.email, "yok@example.com", ""):
        denied = post(admin, csrf_from, f"/services/{no}/assign", {"technician": target})
        assert denied.status_code == 400, target
    assert assigned_to(flow, no) == other.id and len(history_rows(flow, no)) == rows

    # 3) müşteri ve teknisyen atayamaz: 403, atama değişmez
    buyer = customer_session(flow, record, new_client, login)
    assert (
        post(
            buyer,
            csrf_from,
            f"/services/{no}/assign",
            {"technician": "usta@example.com"},
            "/my/services",
        ).status_code
        == 403
    )
    tech_session = session_as(new_client(), login, flow.staff)
    assert (
        post(
            tech_session, csrf_from, f"/services/{no}/assign", {"technician": "usta@example.com"}
        ).status_code
        == 403
    )
    assert assigned_to(flow, no) == other.id and len(history_rows(flow, no)) == rows
    # servis katmanı da kendi başına yetkiyi denetler (web korumasından bağımsız)
    for actor in (flow.staff, record.customer):
        with pytest.raises(ForbiddenError):
            sf.assign_technician(flow.factory, actor, no, "usta@example.com")
    assert assigned_to(flow, no) == other.id
    # müşteri ekranı atama satırını göstermez
    assert "Atama" not in buyer.get(f"/my/services/{no}").text

    # "benim görevlerim": teknisyen yalnız kendine atananları süzebilir
    unassigned = flow.create().tracking_no
    mine = tech_session.get("/services?mine=true").text
    assert no in mine and unassigned not in mine

    # yarım kalan atama geri alınır: denetim satırı yazılamazsa atama da yazılmaz
    def boom(name):
        if name == "assign.before_audit":
            raise RuntimeError("enjekte edilen hata")

    hooks.injector = boom
    with pytest.raises(RuntimeError):
        post(admin, csrf_from, f"/services/{no}/assign", {"technician": "usta@example.com"})
    hooks.injector = None
    assert assigned_to(flow, no) == other.id and len(history_rows(flow, no)) == rows

    # kapalı kayıtta atama yapılmaz; bilinmeyen takip no 404
    closed = flow.create().tracking_no
    sf.return_unrepaired(flow.factory, flow.staff, closed, "Müşteri vazgeçti")
    assert (
        post(
            admin, csrf_from, f"/services/{closed}/assign", {"technician": "usta@example.com"}
        ).status_code
        == 409
    )
    assert assigned_to(flow, closed) is None
    assert post(admin, csrf_from, "/services/SRV-1/assign", {"technician": "x"}).status_code == 404
    with flow.app.state.session_factory() as db:  # atama teknisyenin işlem yetkisini değiştirmez
        assert db.scalar(select(func.count()).select_from(User)) >= 4


def _stats_text(admin):
    return admin.get("/admin/stats").text


@pytest.mark.tc("TC-S-12")
@pytest.mark.req("FR-18", "BR-16", "NFR-03")
@pytest.mark.level("system")
def test_admin_statistics_split_delivered_revenue_from_returns_and_block_others(
    flow, new_client, login
):
    admin = session_as(new_client(), login, flow.admin)
    # 3) kayıtsız veritabanında sıfırlar; veri uydurulmaz
    empty = _stats_text(admin)
    assert "Tamamlanmış tamir</dt><dd>0</dd>" in empty and "0,00 TL" in empty
    assert "Tamirsiz iade</dt><dd>0 " in empty

    # 1) bir ücretli teslim (1.800,00 TL) ve bir tamirsiz iade
    code = flow.product("PRD-T1", price_kurus=75_000)
    done = flow.to_approved(flow.create(), [(code, 2)], 50_000, 1000).tracking_no
    sf.record_payment(flow.factory, flow.staff, done, 180_000)
    sf.start_repair(flow.factory, flow.staff, done)
    sf.mark_ready(flow.factory, flow.staff, done)
    sf.deliver(flow.factory, flow.staff, done)
    sf.return_unrepaired(flow.factory, flow.staff, flow.create().tracking_no, "Onarılamıyor")
    page = _stats_text(admin)
    assert "Tamamlanmış tamir</dt><dd>1</dd>" in page and "1.800,00 TL" in page
    assert "Tamirsiz iade</dt><dd>1 " in page

    # 2) müşteri ve teknisyen aynı ekrana giremez
    buyer = customer_session(flow, flow.create(), new_client, login)
    assert buyer.get("/admin/stats").status_code == 403
    assert session_as(new_client(), login, flow.staff).get("/admin/stats").status_code == 403
    assert new_client().get("/admin/stats").status_code == 303


@pytest.mark.tc("TC-S-05")
@pytest.mark.req("FR-07", "FR-08", "BR-16")
@pytest.mark.level("system")
def test_return_unrepaired_keeps_repair_count_and_revenue_unchanged_steps_3_4_only(
    flow, new_client, login, csrf_from
):
    code = flow.product("PRD-T1", price_kurus=75_000)
    paid = flow.to_approved(flow.create(), [(code, 2)], 50_000, 1000).tracking_no
    sf.record_payment(flow.factory, flow.staff, paid, 180_000)
    sf.start_repair(flow.factory, flow.staff, paid)
    sf.mark_ready(flow.factory, flow.staff, paid)
    sf.deliver(flow.factory, flow.staff, paid)
    asked = flow.create()
    waiting = flow.to_awaiting(asked, [(code, 2)]).tracking_no  # teklif 1.800,00 TL
    waiting_staff = flow.to_awaiting(flow.create(), [(code, 2)]).tracking_no
    admin = session_as(new_client(), login, flow.admin)
    before = _stats_text(admin)
    assert "Tamamlanmış tamir</dt><dd>1</dd>" in before and "Tamirsiz iade</dt><dd>0 " in before

    staff = session_as(new_client(), login, flow.staff)
    # 1) müşteri kendi teklifini reddeder (gerekçe isteğe bağlı)
    customer = customer_session(flow, asked, new_client, login)
    refused = post(
        customer,
        csrf_from,
        f"/my/services/{waiting}/quote/decision",
        {"decision": "reject", "reason": "Fiyat yüksek"},
        page=f"/my/services/{waiting}",
    )
    assert refused.status_code == 303 and flow.status_of(waiting) == "RETURNED_UNREPAIRED"
    assert "Müşteri reddetti: Fiyat yüksek" in staff.get(f"/services/{waiting}").text
    # 2) ret sonrası tamire geçiş denenir: kayıt kapalı → reddedilir
    assert (
        post(staff, csrf_from, f"/services/{waiting}/transition", {"to": "IN_REPAIR"}).status_code
        == 409
    )
    # 3) personelin gerekçeli tamirsiz iadesi de aynı sonucu verir
    assert (
        post(
            staff,
            csrf_from,
            f"/services/{waiting_staff}/return",
            {"reason": "Müşteri teklifi kabul etmedi"},
        ).status_code
        == 303
    )
    assert flow.status_of(waiting_staff) == "RETURNED_UNREPAIRED"
    # 4) istatistik: tamamlanmış tamir ve gelir artmaz, iadeler ayrı sayılır
    after = _stats_text(admin)
    assert "Tamamlanmış tamir</dt><dd>1</dd>" in after and "1.800,00 TL" in after
    assert "Tamirsiz iade</dt><dd>2 " in after and "3.600,00 TL" not in after


@pytest.mark.tc("TC-S-10")
@pytest.mark.req("FR-16", "NFR-03")
@pytest.mark.level("system")
def test_history_analysis_needs_three_filled_records_shows_sources_and_blocks_customers(
    flow, new_client, login
):
    ram = [
        flow.history_row("RAM_BELLEK", kurus, days)
        for kurus, days in ((100_000, 1), (150_000, 2), (200_000, 3))
    ]
    flow.history_row("RAM_BELLEK", 999_900, 5, status="RETURNED_UNREPAIRED")  # sayılmaz
    for kurus, days in ((100_000, 1), (200_000, 2)):
        flow.history_row("DEPOLAMA", kurus, days)  # yalnız 2 kayıt
    flow.history_row("YAZILIM_OS", 100_000, 1)
    flow.history_row("YAZILIM_OS", 200_000, 2)
    flow.history_row("YAZILIM_OS", None, 3)  # ücret alanı boş: hesaba girmez
    tech = session_as(new_client(), login, flow.staff)

    # 1) üç tür: ≥3 → ortalama + kaynak ID; 2 / 0 / boş alanlı → yetersiz veri, sayı yok
    enough = tech.get("/history-analysis?category=RAM_BELLEK").text
    assert "1.500,00 TL" in enough and "2,0 gün" in enough and "3 benzer kayıt" in enough
    assert all(no in enough for no in ram) and "kesin teşhis" in enough
    assert "9.999,00 TL" not in enough
    for category in ("DEPOLAMA", "SOGUTMA", "YAZILIM_OS"):
        text = tech.get(f"/history-analysis?category={category}").text
        assert "Yetersiz veri" in text and "Ortalama ücret" not in text, category
    assert (
        "Yetersiz veri"
        in tech.get("/history-analysis?category=RAM_BELLEK&device_type=desktop").text
    )
    assert tech.get("/history-analysis?category=UYDURMA").status_code == 400
    assert "Yetersiz veri" not in tech.get("/history-analysis").text  # kategorisiz: boş ekran

    # sorgu anonim: müşteri adı, telefon ve e-posta ekrana gelmez
    sample = flow.create()
    assert "05320000000" not in enough and sample.email not in enough

    # 2) müşteri 403, oturumsuz giriş sayfasına yönlenir; yönetici de görebilir
    buyer = customer_session(flow, sample, new_client, login)
    assert buyer.get("/history-analysis?category=RAM_BELLEK").status_code == 403
    assert new_client().get("/history-analysis").status_code == 303
    admin = session_as(new_client(), login, flow.admin)
    assert "1.500,00 TL" in admin.get("/history-analysis?category=RAM_BELLEK").text
