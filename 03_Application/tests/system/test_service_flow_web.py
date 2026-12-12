"""TC-S-02, 04, 06, 11, 13: servis akışı HTTP üzerinden (TestClient, sentetik veri)."""

import re

import pytest

from app.services import service_flow as sf

SECRET = re.compile(r'class="secret">([^<]+)<')


def staff_client(flow, new_client, login):
    client = new_client()
    assert login(client, flow.staff.email, flow.staff.password).status_code == 303
    return client


def customer_client(flow, record, new_client, login):
    password = flow.activate(record)
    client = new_client()
    assert login(client, record.email, password).status_code == 303
    return client


def post(client, csrf_from, path, data=None, page="/dashboard"):
    body = {"csrf_token": csrf_from(client, page), **(data or {})}
    return client.post(path, data=body)


NEW_REQUEST = {
    "first_name": "Deniz",
    "last_name": "Örnek",
    "phone": "05320001122",
    "email": "deniz@example.com",
    "device_type": "laptop",
    "brand": "Marka",
    "model": "Model",
    "serial_no": "SN-9",
    "expected_delivery_date": "2027-01-20",
    "fault_description": "Ekran titriyor ve kapanıyor",
}


@pytest.mark.tc("TC-S-02")
@pytest.mark.req("FR-02", "FR-03")
@pytest.mark.level("system")
def test_new_customer_and_device_then_existing_customer_is_reused(
    flow, new_client, login, csrf_from
):
    client = staff_client(flow, new_client, login)
    before = flow.counts()

    first = post(client, csrf_from, "/services/new", NEW_REQUEST)
    assert first.status_code == 200 and first.headers["cache-control"] == "no-store"
    tracking_1 = re.search(r"SRV-\d{8}-\d{5}", first.text).group(0)
    temp = SECRET.search(first.text)
    assert temp and len(temp.group(1)) >= 12  # geçici parola yalnız bu yanıtta gösterilir
    assert flow.status_of(tracking_1) == "RECEIVED"

    # mevcut e-postayla yeni cihaz: hesap yeniden kullanılır, yeni numara, parola kartı yok
    second = post(
        client,
        csrf_from,
        "/services/new",
        {**NEW_REQUEST, "model": "Başka", "first_name": "", "fault_category": "RAM_BELLEK"},
    )
    tracking_2 = re.search(r"SRV-\d{8}-\d{5}", second.text).group(0)
    assert tracking_2 != tracking_1 and not SECRET.search(second.text)
    assert "Mevcut müşteri hesabı kullanıldı" in second.text
    after = flow.counts()
    assert after["users"] == before["users"] + 1 and after["customers"] == before["customers"] + 1
    assert after["service_requests"] == before["service_requests"] + 2

    # arıza kategorisi (ADR-17) kaydedilir; kayıt açmak yalnız personele açıktır (FR-03, UC-02)
    assert "Bellek (RAM)" in client.get(f"/services/{tracking_2}").text
    outsider = flow.create()
    buyer = customer_client(flow, outsider, new_client, login)
    count = flow.counts()["service_requests"]
    assert buyer.get("/services/new").status_code == 403
    assert post(buyer, csrf_from, "/services/new", NEW_REQUEST, "/my/services").status_code == 403
    assert flow.counts()["service_requests"] == count

    # personel listesi: takip no / soyad (Türkçe büyük-küçük harf duyarsız) ve durum süzgeci
    found = client.get("/services?q=ÖRNEK")
    assert tracking_1 in found.text and tracking_2 in found.text
    assert tracking_1 not in client.get("/services?q=bulunmayan").text
    assert tracking_1 in client.get(f"/services?q={tracking_1.lower()}&status=RECEIVED").text
    assert tracking_1 not in client.get("/services?status=DELIVERED").text

    # yeni hesaba geçici parolayla giriş yapılabilir ve parola değişimi istenir
    other = new_client()
    assert (
        login(other, "deniz@example.com", temp.group(1)).headers["location"] == "/password/change"
    )
    # parola, ikinci yanıtta ve detay sayfasında tekrar gösterilmez
    assert temp.group(1) not in client.get(f"/services/{tracking_1}").text


@pytest.mark.tc("TC-S-04")
@pytest.mark.req("FR-05", "FR-06", "FR-07")
@pytest.mark.level("system")
def test_diagnosis_quote_customer_approval_then_repair_and_no_repair_without_approval(
    flow, new_client, login, csrf_from
):
    code = flow.product("PRD-T1", price_kurus=75_000)
    record = flow.create()
    no = record.tracking_no
    staff = staff_client(flow, new_client, login)
    customer = customer_client(flow, record, new_client, login)

    # 1) incelemeye al
    assert post(staff, csrf_from, f"/services/{no}/diagnosis").status_code == 303
    assert flow.status_of(no) == "DIAGNOSING"
    # 2) onaysız tamir: reddedilir, durum değişmez
    refused = post(staff, csrf_from, f"/services/{no}/transition", {"to": "IN_REPAIR"})
    assert refused.status_code == 409 and "onayı olmadan tamir" in refused.text
    assert flow.status_of(no) == "DIAGNOSING"
    # 3) teklif: 2 × 750 + 500, %10 → 1.800,00 TL
    saved = post(
        staff,
        csrf_from,
        f"/services/{no}/quote",
        {
            "product_code": [code, "", "", ""],
            "qty": ["2", "", "", ""],
            "labor": "500,00",
            "discount": "10",
        },
    )
    assert saved.status_code == 303 and flow.status_of(no) == "AWAITING_APPROVAL"
    assert "1.800,00 TL" in staff.get(f"/services/{no}").text
    # tamir hâlâ başlatılamaz
    assert (
        post(staff, csrf_from, f"/services/{no}/transition", {"to": "IN_REPAIR"}).status_code == 409
    )
    # 4) müşteri kendi teklifini görür; geçersiz karar reddedilir; onaylar
    page = customer.get(f"/my/services/{no}")
    assert page.status_code == 200 and "1.800,00 TL" in page.text
    junk = post(customer, csrf_from, f"/my/services/{no}/quote/decision", {"decision": "belki"})
    assert junk.status_code == 400 and "Geçersiz karar" in junk.text
    assert flow.status_of(no) == "AWAITING_APPROVAL"
    approved = post(
        customer, csrf_from, f"/my/services/{no}/quote/decision", {"decision": "approve"}
    )
    assert approved.status_code == 303 and flow.status_of(no) == "APPROVED"
    # 5) teknisyen tamiri başlatır
    assert (
        post(staff, csrf_from, f"/services/{no}/transition", {"to": "IN_REPAIR"}).status_code == 303
    )
    assert flow.status_of(no) == "IN_REPAIR"
    # personel müşteri onay uç noktasını, müşteri personel uç noktasını kullanamaz
    assert (
        post(
            staff, csrf_from, f"/my/services/{no}/quote/decision", {"decision": "approve"}
        ).status_code
        == 403
    )
    assert post(customer, csrf_from, f"/services/{no}/diagnosis").status_code == 403


@pytest.mark.tc("TC-S-06")
@pytest.mark.req("FR-08", "BR-05", "BR-06", "BR-09")
@pytest.mark.level("system")
def test_delivery_requires_full_payment_then_locks_and_unrepaired_return_needs_reason(
    flow, new_client, login, csrf_from
):
    code = flow.product("PRD-T1", price_kurus=75_000)
    ready = flow.to_approved(flow.create(), [(code, 2)], 50_000, 1000)  # nihai 1.800,00 TL
    sf.start_repair(flow.factory, flow.staff, ready.tracking_no)
    sf.mark_ready(flow.factory, flow.staff, ready.tracking_no)
    in_repair = flow.to_approved(flow.create(), [(code, 2)], 50_000, 1000)
    sf.start_repair(flow.factory, flow.staff, in_repair.tracking_no)
    staff = staff_client(flow, new_client, login)
    no = ready.tracking_no

    # 1) ödemesiz teslim; 2) IN_REPAIR'de teslim
    unpaid = post(staff, csrf_from, f"/services/{no}/deliver")
    assert unpaid.status_code == 409 and "Ödeme tamamlanmadan" in unpaid.text
    wrong = post(staff, csrf_from, f"/services/{in_repair.tracking_no}/deliver")
    assert wrong.status_code == 409 and "teslime hazır" in wrong.text
    assert flow.status_of(no) == "READY"

    # 6) tutarı aşan, 0, negatif ve karışık biçimli ödeme reddedilir; kayıt oluşmaz
    for bad in ("1800,01", "0", "-5", "1.800,00", "abc", ""):
        answer = post(staff, csrf_from, f"/services/{no}/payments", {"amount": bad})
        assert answer.status_code == 400, bad
    assert flow.counts()["payments"] == 0

    # 3-4) kısmi ödeme serbest; toplam tamamlanana kadar teslim yok
    assert (
        post(staff, csrf_from, f"/services/{no}/payments", {"amount": "1000,00"}).status_code == 303
    )
    partial = post(staff, csrf_from, f"/services/{no}/deliver")
    assert partial.status_code == 409 and "800,00 TL" in staff.get(f"/services/{no}").text
    assert (
        post(staff, csrf_from, f"/services/{no}/payments", {"amount": "800,00"}).status_code == 303
    )
    assert post(staff, csrf_from, f"/services/{no}/deliver").status_code == 303
    assert flow.status_of(no) == "DELIVERED"

    # 5) teslimden sonra kayıt kilitli: hiçbir işlem kabul edilmez
    page = staff.get(f"/services/{no}")
    assert "kapalıdır" in page.text and 'action="/services/' + no + '/deliver"' not in page.text
    for path, data in [
        (f"/services/{no}/payments", {"amount": "1,00"}),
        (f"/services/{no}/transition", {"to": "READY"}),
        (f"/services/{no}/return", {"reason": "geç kalındı"}),
        (f"/services/{no}/diagnosis", {}),
    ]:
        assert post(staff, csrf_from, path, data).status_code in (400, 409), path
    assert flow.status_of(no) == "DELIVERED"

    # tamirsiz iade: gerekçesiz red; gerekçeyle RETURNED_UNREPAIRED; sonra kilitli; tamirdeyken yok
    fresh = flow.create()
    nofresh = fresh.tracking_no
    assert (
        post(staff, csrf_from, f"/services/{nofresh}/return", {"reason": "  "}).status_code == 409
    )
    assert flow.status_of(nofresh) == "RECEIVED"
    assert (
        post(
            staff, csrf_from, f"/services/{in_repair.tracking_no}/return", {"reason": "x"}
        ).status_code
        == 409
    )
    assert (
        post(
            staff, csrf_from, f"/services/{nofresh}/return", {"reason": "Müşteri vazgeçti"}
        ).status_code
        == 303
    )
    assert flow.status_of(nofresh) == "RETURNED_UNREPAIRED"
    assert post(staff, csrf_from, f"/services/{nofresh}/diagnosis").status_code == 409


@pytest.mark.tc("TC-S-11")
@pytest.mark.req("FR-17", "BR-08")
@pytest.mark.level("system")
def test_customer_sees_only_own_records_and_invalid_ids_fail_safely(flow, new_client, login):
    mine, theirs = flow.create(), flow.create(fault="Başkasının gizli arıza kaydı metni")
    client = customer_client(flow, mine, new_client, login)

    assert mine.tracking_no in client.get("/my/services").text
    assert theirs.tracking_no not in client.get("/my/services").text
    assert client.get(f"/my/services/{mine.tracking_no}").status_code == 200

    other = client.get(f"/my/services/{theirs.tracking_no}")
    assert other.status_code == 403 and "gizli arıza" not in other.text
    assert "size ait değil" in other.text
    assert client.get(f"/services/{mine.tracking_no}").status_code == 403  # personel ekranı

    for bad in ("SRV-1", "-1", "0", "99999999999999999999", "SRV-20990101-99999", "../etc/passwd"):
        assert client.get(f"/my/services/{bad}").status_code == 404, bad
    assert new_client().get(f"/my/services/{mine.tracking_no}").status_code == 303  # oturumsuz


@pytest.mark.tc("TC-S-13")
@pytest.mark.req("FR-20")
@pytest.mark.level("system")
def test_invalid_input_is_rejected_with_message_and_nothing_changes(
    flow, new_client, login, csrf_from
):
    code = flow.product("PRD-T1", price_kurus=75_000, stock=5)
    record = flow.create()
    no = record.tracking_no
    sf.start_diagnosis(flow.factory, flow.staff, no)
    approved = flow.to_approved(flow.create())
    staff = staff_client(flow, new_client, login)
    before = flow.counts()

    # yeni kayıt: kısa açıklama, çok uzun Unicode, boş gövde
    short = post(
        staff, csrf_from, "/services/new", {**NEW_REQUEST, "fault_description": "Açılmıyor"}
    )
    assert short.status_code == 400 and "10-500" in short.text
    long_text = post(
        staff, csrf_from, "/services/new", {**NEW_REQUEST, "fault_description": "ğ" * 501}
    )
    assert long_text.status_code == 400
    bad_category = post(
        staff, csrf_from, "/services/new", {**NEW_REQUEST, "fault_category": "UYDURMA"}
    )
    assert bad_category.status_code == 400 and "kategorisi" in bad_category.text
    empty = post(staff, csrf_from, "/services/new")
    assert empty.status_code == 400 and 'role="alert"' in empty.text  # açıklayıcı hata

    # teklif: %31 indirim, negatif işçilik, negatif ve ondalık adet, bilinmeyen ürün
    def quote(**override):
        data = {
            "product_code": [code, "", "", ""],
            "qty": ["1", "", "", ""],
            "labor": "100,00",
            "discount": "0",
        }
        return post(staff, csrf_from, f"/services/{no}/quote", {**data, **override})

    assert "İndirim" in quote(discount="31").text and quote(discount="31").status_code == 400
    assert "negatif" in quote(labor="-100").text
    assert quote(qty=["-1", "", "", ""]).status_code == 400
    assert quote(qty=["1.5", "", "", ""]).status_code == 400
    assert quote(product_code=["PRD-YOK", "", "", ""]).status_code == 400
    assert flow.status_of(no) == "DIAGNOSING"

    # parça: negatif adet; stok değişmez
    for qty in ("-1", "0", "1.5", ""):
        assert (
            post(
                staff,
                csrf_from,
                f"/services/{approved.tracking_no}/parts",
                {"product_code": code, "qty": qty},
            ).status_code
            == 400
        ), qty

    # elle değiştirilmiş alanlar yok sayılır: status/price/discount formda hiç kabul edilmez
    tampered = post(
        staff,
        csrf_from,
        f"/services/{approved.tracking_no}/transition",
        {"to": "IN_REPAIR", "status": "DELIVERED", "price": "1", "discount": "99"},
    )
    assert tampered.status_code == 303 and flow.status_of(approved.tracking_no) == "IN_REPAIR"
    assert (
        post(staff, csrf_from, f"/services/{no}/transition", {"to": "DELIVERED"}).status_code == 400
    )
    assert flow.status_of(no) == "DIAGNOSING"

    after = flow.counts()
    assert {
        k: after[k]
        for k in (
            "users",
            "customers",
            "service_requests",
            "quote_lines",
            "service_parts",
            "payments",
        )
    } == {
        k: before[k]
        for k in (
            "users",
            "customers",
            "service_requests",
            "quote_lines",
            "service_parts",
            "payments",
        )
    }
    with flow.app.state.session_factory() as db:
        from sqlalchemy import select

        from app.models import Product

        assert db.scalars(select(Product.stock).where(Product.code == code)).one() == 5

    # <script> içeren açıklama kabul edilir ama ekranda kaçırılır
    script = "<script>alert(1)</script> ekran sorunu"
    ok = post(
        staff,
        csrf_from,
        "/services/new",
        {**NEW_REQUEST, "email": "xss@example.com", "fault_description": script},
    )
    shown = staff.get(f"/services/{re.search(r'SRV-\d{8}-\d{5}', ok.text).group(0)}").text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in shown and "<script>alert(1)" not in shown

    # eksik çerez / belirteç: reddedilir
    anonymous = new_client()
    assert anonymous.post("/services/new", data=NEW_REQUEST).status_code == 403
    assert staff.post(f"/services/{no}/diagnosis", data={}).status_code == 403  # CSRF alanı yok


@pytest.mark.supporting("ADR-10: ret uç noktası yetkisi ve doğrulaması (403/400/anonim)")
def test_quote_reject_endpoint_is_owner_only_and_validates_reason(
    flow, new_client, login, csrf_from
):
    record = flow.to_awaiting(flow.create(), [])
    stranger = flow.create()
    no = record.tracking_no
    path = f"/my/services/{no}/quote/decision"
    mine = customer_client(flow, record, new_client, login)
    other = customer_client(flow, stranger, new_client, login)
    staff = staff_client(flow, new_client, login)
    # başkası, personel ve anonim reddedemez; durum değişmez
    assert post(other, csrf_from, path, {"decision": "reject"}).status_code == 403
    assert post(staff, csrf_from, path, {"decision": "reject"}).status_code == 403
    assert new_client().post(path, data={"decision": "reject"}).status_code in (303, 403)
    assert flow.status_of(no) == "AWAITING_APPROVAL"
    # 501 karakter: 400, durum değişmez
    long = post(mine, csrf_from, path, {"decision": "reject", "reason": "x" * 501})
    assert long.status_code == 400 and "500" in long.text
    assert flow.status_of(no) == "AWAITING_APPROVAL"
    # düğme ekranda görünür; ret sonrası ikinci karar 409
    assert "Teklifi reddet" in mine.get(f"/my/services/{no}").text
    assert post(mine, csrf_from, path, {"decision": "reject"}).status_code == 303
    assert flow.status_of(no) == "RETURNED_UNREPAIRED"
    assert post(mine, csrf_from, path, {"decision": "approve"}).status_code == 409


@pytest.mark.tc("TC-S-11")
@pytest.mark.req("FR-17")
@pytest.mark.level("system")
@pytest.mark.supporting("DEF-02 / Issue #8 regresyonu")
def test_history_times_shown_in_istanbul_time_to_customer_and_staff(
    flow, new_client, login, monkeypatch
):
    from datetime import UTC, datetime

    from app.services import clock

    monkeypatch.setattr(clock, "now", lambda: datetime(2027, 1, 10, 7, 5, 0, tzinfo=UTC))
    record = flow.create()
    customer = customer_client(flow, record, new_client, login)
    staff = staff_client(flow, new_client, login)

    for page in (
        customer.get(f"/my/services/{record.tracking_no}"),
        staff.get(f"/services/{record.tracking_no}"),
    ):
        assert page.status_code == 200
        assert "10.01.2027 10:05" in page.text  # UTC 07:05 -> Europe/Istanbul 10:05
        assert "2027-01-10T07:05" not in page.text  # ham ISO/UTC gösterilmez


def _diagnosing(flow, new_client, login, csrf_from):
    record = flow.create()
    staff = staff_client(flow, new_client, login)
    assert post(staff, csrf_from, f"/services/{record.tracking_no}/diagnosis").status_code == 303
    return record.tracking_no, staff


@pytest.mark.tc("TC-S-04")
@pytest.mark.req("FR-06")
@pytest.mark.level("system")
@pytest.mark.supporting("DEF-03 / Issue #9 regresyonu")
def test_quote_line_with_quantity_but_blank_product_code_gives_clear_message(
    flow, new_client, login, csrf_from
):
    no, staff = _diagnosing(flow, new_client, login, csrf_from)
    bad = post(
        staff,
        csrf_from,
        f"/services/{no}/quote",
        {"product_code": ["", "", "", ""], "qty": ["2", "", "", ""], "labor": "500,00"},
    )
    assert bad.status_code == 400 and "Ürün kodu zorunludur" in bad.text
    assert "Ürün bulunamadı" not in bad.text
    assert flow.status_of(no) == "DIAGNOSING"  # teklif oluşmadı


@pytest.mark.tc("TC-S-04")
@pytest.mark.req("FR-06")
@pytest.mark.level("system")
@pytest.mark.supporting("DEF-03 / Issue #9 regresyonu")
def test_quote_service_layer_rejects_blank_code_directly(flow):
    from app.domain.errors import ValidationError

    record = flow.create()
    sf.start_diagnosis(flow.factory, flow.staff, record.tracking_no)
    with pytest.raises(ValidationError, match="Ürün kodu zorunludur"):
        sf.create_quote(flow.factory, flow.staff, record.tracking_no, [("  ", 1)], 50_000, 0)


@pytest.mark.tc("TC-S-04")
@pytest.mark.req("FR-06")
@pytest.mark.level("system")
@pytest.mark.supporting("DEF-04 / Issue #10 regresyonu")
def test_quote_form_keeps_entered_values_after_error(flow, new_client, login, csrf_from):
    code = flow.product("PRD-T4", price_kurus=75_000)
    no, staff = _diagnosing(flow, new_client, login, csrf_from)
    bad = post(
        staff,
        csrf_from,
        f"/services/{no}/quote",
        {
            "product_code": [code, "", "PRD-YOK", ""],
            "qty": ["3", "2", "x", ""],
            "labor": "750,00",
            "discount": "12",
        },
    )
    assert bad.status_code == 400
    html = bad.text
    assert f'value="{code}"' in html and 'value="3"' in html
    assert 'value="PRD-YOK"' in html and 'value="x"' in html
    assert 'value="750,00"' in html and 'value="12"' in html
    assert 'value="0"' not in html.split('name="discount"')[1].split(">")[0]  # varsayılan ezildi
    # hata sonrası düzeltip yeniden gönderince kayıt oluşur
    ok = post(
        staff,
        csrf_from,
        f"/services/{no}/quote",
        {"product_code": [code, "", "", ""], "qty": ["3", "", "", ""], "labor": "750,00"},
    )
    assert ok.status_code == 303 and flow.status_of(no) == "AWAITING_APPROVAL"


@pytest.mark.tc("TC-S-04")
@pytest.mark.req("FR-06")
@pytest.mark.level("system")
@pytest.mark.supporting("DEF-04 / Issue #10 regresyonu")
def test_quote_form_values_are_html_escaped_on_redisplay(flow, new_client, login, csrf_from):
    no, staff = _diagnosing(flow, new_client, login, csrf_from)
    bad = post(
        staff,
        csrf_from,
        f"/services/{no}/quote",
        {
            "product_code": ['"><script>x</script>', "", "", ""],
            "qty": ["1", "", "", ""],
            "labor": "5",
        },
    )
    assert "<script>x</script>" not in bad.text
