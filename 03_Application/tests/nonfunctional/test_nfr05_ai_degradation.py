"""TC-N-05 (NFR-05): AI kapalı / yavaş / bozuk JSON döndürürken manuel arama ve servis çalışır."""

from __future__ import annotations

import dataclasses
import re

import pytest

from app.ai.providers import FakeClient, FallbackClient, LLMUnavailable, RulesClient

pytestmark = [pytest.mark.level("nfr")]

TOKEN = re.compile(r'name="csrf_token"\s+value="([^"]+)"')
NEW_REQUEST = {
    "first_name": "Enjeksiyon",
    "last_name": "Deneme",
    "phone": "05320007777",
    "email": "nfr05@example.com",
    "device_type": "laptop",
    "brand": "Marka",
    "model": "Model",
    "serial_no": "SN-NFR05",
    "fault_description": "Ekran titriyor ve kapanıyor",
    "expected_delivery_date": "2027-01-20",
}


def _token(client, path):
    return TOKEN.search(client.get(path).text).group(1)


def _injections(app):
    """Üç enjeksiyon durumu: sağlayıcı kapalı, yavaş (1 sn bütçeyi aşar), bozuk JSON döndüren."""
    clock = app.state.clock  # gerçek saat: yavaş durum gerçekten beklenir (1 sn bütçe)
    return {
        "kapali": FakeClient(clock, fail=LLMUnavailable("kapalı", "unavailable")),
        "yavas": FakeClient(clock, delay_s=3.0),
        "bozuk_json": FakeClient(clock, raw_intents=["{bozuk json", "{bozuk json"]),
    }


@pytest.mark.tc("TC-N-05")
@pytest.mark.req("NFR-05", "FR-14")
@pytest.mark.parametrize("state", ["kapali", "yavas", "bozuk_json"])
def test_user_is_informed_and_manual_search_and_service_creation_keep_working(
    state, app, seeded, seeded_session
):
    app.state.config = dataclasses.replace(app.state.config, ai_total_timeout_s=1.0)
    client = _injections(app)[state]
    app.state.llm = client

    customer = seeded_session("CUSTOMER", 2)
    staff = seeded_session("TECHNICIAN", 1)

    # 1) doğal dil sorgusu: kullanıcı bilgilendirilir (hata bildirimi + manuel arama bağlantısı)
    asked = customer.post(
        "/ai-search",
        data={
            "csrf_token": _token(customer, "/ai-search"),
            "q": "32 GB RAM yapmak istiyorum",
            "device": "DEV-01",
        },
    )
    assert asked.status_code == 200
    assert 'class="notice notice-error"' in asked.text, "kullanıcıya hata bildirimi gösterilmedi"
    assert 'href="/search"' in asked.text  # "Manuel aramaya geç"
    assert re.search(r"AI şu an kullanılamıyor|zaman aşımı|anlaşılamadı|Zaman aşımı", asked.text)
    assert "Uygun ürünler" not in asked.text  # AI başarısızken sahte sonuç uydurulmaz

    # 2) aynı durumda manuel arama çalışır: gerçek katalog sonucu döner
    manual = customer.get("/search?device=DEV-01&category=RAM&target_gb=32&mode=add")
    assert manual.status_code == 200 and re.search(r"PRD-\d+", manual.text)
    # 3) aynı durumda servis kaydı oluşturma çalışır
    created = staff.post(
        "/services/new", data={"csrf_token": _token(staff, "/services/new"), **NEW_REQUEST}
    )
    assert created.status_code == 200 and re.search(r"SRV-\d{8}-\d{5}", created.text)
    assert app.state.llm.calls or state == "kapali"  # AI yolu gerçekten denendi


@pytest.mark.tc("TC-N-05")
@pytest.mark.req("NFR-05", "FR-14")
def test_configured_ai_provider_without_key_falls_back_to_rules_with_notice(
    app, seeded, seeded_session
):
    """Gerçek yapılandırma yolu: anahtarı olmayan Groq → kurallı sağlayıcıya düşüş + ekran notu."""
    from app.ai.providers import GroqClient

    broken = FallbackClient(GroqClient("", "openai/gpt-oss-20b"), RulesClient())
    app.state.llm = broken
    customer = seeded_session("CUSTOMER", 2)
    page = customer.post(
        "/ai-search",
        data={
            "csrf_token": _token(customer, "/ai-search"),
            "q": "32 GB RAM yapmak istiyorum",
            "device": "DEV-01",
        },
    )
    assert page.status_code == 200
    assert "AI kullanılamadı, kural tabanlı sonuç gösteriliyor." in page.text
    assert re.search(r"PRD-\d+", page.text)  # kurallı sonuç yine de gelir
