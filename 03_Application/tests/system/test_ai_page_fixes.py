"""/ai-search kusurları (canlı Groq denemesinde görüldü): tekrar eden cümle, boş açıklama,
cihaz satırı, bütçe mesajı, AI metninin gereksiz atılması (TC-S-08)."""

import re

import pytest

from app.ai.providers import FakeClient, RulesClient

RAM32 = {"task": "hardware_search", "category": "RAM", "target_total_gb": 32, "mode": "add"}


def visible(html):
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))


def ask(client, csrf_from, query, device=""):
    token = csrf_from(client, "/ai-search")
    return client.post("/ai-search", data={"csrf_token": token, "q": query, "device": device})


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-14", "NFR-06")
@pytest.mark.level("system")
def test_uncertain_info_is_a_single_sentence_on_the_page(app, seeded_session, csrf_from):
    app.state.llm = RulesClient()
    client = seeded_session("CUSTOMER", 2)
    for device in ("DEV-10", "DEV-01"):
        query = "32 GB RAM yapmak istiyorum" + (" bütçem 100 TL" if device == "DEV-01" else "")
        html = ask(client, csrf_from, query, device).text
        text = visible(html)
        assert text.count("doğrulayam") == 1, (device, text.count("doğrulayam"))
        assert html.count("<h2>Emin değilim</h2>") == 1  # bölüm başlığı bir kez


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "NFR-06")
@pytest.mark.level("system")
def test_unresolved_device_shows_only_message_and_no_ai_section_or_data(
    app, seeded_session, csrf_from
):
    fake = FakeClient(app.state.clock, raw_intents=[RAM32], explanation="Hiç veri yok.")
    app.state.llm = fake
    page = ask(seeded_session("CUSTOMER", 2), csrf_from, "Corsair XYZ-9999 32 GB RAM istiyorum")
    text = visible(page.text)
    assert text.count("Cihaz modeli bulunamadı; listeden bir cihaz modeli seçin.") == 1
    assert "AI açıklaması" not in text and "Hiç veri yok" not in text  # LLM hiç çağrılmaz
    assert not [c for c in fake.calls if c["step"] == "explain"]
    assert "Uygun ürünler" not in text and "Elenenler" not in text and "Emin değilim" not in text
    assert "Manuel aramaya geç" in text and "Cihaz:" not in text


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-13", "NFR-06")
@pytest.mark.level("system")
def test_resolved_device_is_shown_under_the_title(app, seeded_session, csrf_from):
    app.state.llm = RulesClient()
    client = seeded_session("CUSTOMER", 2)
    text = visible(ask(client, csrf_from, "HP ProBook 445 G9 için 32 GB RAM istiyorum").text)
    assert "Cihaz: DEV-01 · HP ProBook 445" in text  # metinden bulunan cihaz
    picked = visible(ask(client, csrf_from, "32 GB RAM yapmak istiyorum", "DEV-02").text)
    assert "Cihaz: DEV-02 · Lenovo LOQ 15IRX9" in picked  # listeden seçilen cihaz


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-14", "NFR-06")
@pytest.mark.level("system")
@pytest.mark.parametrize("device", ["DEV-01", "DEV-02"])
def test_no_product_within_budget_gets_an_explicit_message(app, seeded_session, csrf_from, device):
    fake = FakeClient(app.state.clock, raw_intents=[{**RAM32, "budget_tl": 1}])
    app.state.llm = fake
    text = visible(
        ask(seeded_session("CUSTOMER", 2), csrf_from, "32 GB RAM bütçem 1 TL", device).text
    )
    assert "Bütçenize (1,00 TL) uyan" in text and "ürün yok" in text
    assert "Elenenler" in text or "Emin değilim" in text  # aşan ürünler yine gösterilir
    # bütçe yokken veya yeterliyken bu mesaj çıkmaz
    app.state.llm = FakeClient(app.state.clock, raw_intents=[{**RAM32, "budget_tl": 100000}])
    ok = visible(ask(seeded_session("CUSTOMER", 2), csrf_from, "32 GB RAM", device).text)
    assert "Bütçenize" not in ok


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("system")
def test_valid_llm_text_mentioning_ids_near_stock_is_not_discarded(app, seeded_session, csrf_from):
    """Yanlış pozitif düzeltmesi: 'Stokta olan PRD-xx ...' cümlesi guard'ı geçer ve gösterilir."""
    from app.models import Product

    with app.state.session_factory() as db:
        product = db.query(Product).filter_by(code="PRD-05").one()
        price = f"{product.price_kurus // 100:,}".replace(",", ".") + ",00 TL"
    sentence = f"Stokta olan PRD-05 ürününün birim fiyatı {price}."
    app.state.llm = FakeClient(app.state.clock, raw_intents=[RAM32], explanation=sentence)
    text = visible(ask(seeded_session("CUSTOMER", 2), csrf_from, "32 GB RAM", "DEV-01").text)
    assert sentence in text and "doğrulanamadığı için atıldı" not in text
    # gerçekten yanlış stok iddiası hâlâ atılır ve kural adı gösterilir
    bad = "PRD-05 stokta 9999 adet var."
    app.state.llm = FakeClient(app.state.clock, raw_intents=[RAM32], explanation=bad)
    text = visible(ask(seeded_session("CUSTOMER", 2), csrf_from, "32 GB RAM", "DEV-01").text)
    assert bad not in text and "atıldı (kural: stok sayısı)" in text
