"""Arayüz düzeltmeleri: tekrar eden mesaj, Türkçe alan etiketi, kısmi cihaz adı (TC-S-08/09)."""

import json
import re

import pytest

from app.ai.providers import RulesClient
from app.services import catalog
from app.web.labels import FIELD_LABELS, field_label, localize

ENGLISH = re.compile(r"\b(?:device|product)\.[a-z_]+|\b[a-z]+_[a-z_]+\b")


def visible_text(html: str) -> str:
    body = re.sub(r"<(script|style)[^>]*>.*?</\\1>", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))


def ask(client, csrf_from, query, device=""):
    token = csrf_from(client, "/ai-search")
    return client.post("/ai-search", data={"csrf_token": token, "q": query, "device": device})


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-14", "NFR-06")
@pytest.mark.level("system")
def test_missing_data_page_shows_each_message_once_and_no_english_field_names(
    app, seeded_session, csrf_from
):
    app.state.llm = RulesClient()
    page = ask(seeded_session("CUSTOMER", 2), csrf_from, "32 GB RAM yapmak istiyorum", "DEV-10")
    text = visible_text(page.text)
    assert "Emin değilim" in text
    # "Eksik bilgi: X" satırı ile "Eksik veri: X, Y" satırı aynı şeyi iki kez söylüyordu: tek satır
    assert "Eksik bilgi:" not in text and text.count("Eksik veri:") >= 1
    # İngilizce alan adı yok; Türkçe etiketler var
    assert not ENGLISH.findall(text), ENGLISH.findall(text)
    assert "Takılı RAM (GB)" in text and "Boş RAM yuvası" in text
    # Mesaj ve açıklama aynı cümleyse tek sefer gösterilir
    assert text.count("Cihaz veya ürün verisi eksik olduğu için") == 1
    assert text.count("ürünün uyumluluğunu eksik veri yüzünden doğrulayamadım") == 1


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "NFR-06")
@pytest.mark.level("system")
def test_not_found_device_message_is_shown_once(app, seeded_session, csrf_from):
    app.state.llm = RulesClient()
    page = ask(seeded_session("CUSTOMER", 2), csrf_from, "Corsair XYZ-9999 32 GB RAM istiyorum")
    text = visible_text(page.text)
    assert text.count("Cihaz modeli bulunamadı; listeden bir cihaz modeli seçin.") == 1


@pytest.mark.tc("TC-S-09")
@pytest.mark.req("FR-15", "NFR-06")
@pytest.mark.level("system")
def test_compare_page_uses_turkish_field_labels(seeded_session):
    page = seeded_session("CUSTOMER", 2).get(
        "/search/compare", params={"device": "DEV-01", "codes": "PRD-02 PRD-05"}
    )
    text = visible_text(page.text)
    assert "Teknik farklar" in text and "Modül kapasitesi (GB)" in text
    assert "module_capacity_gb" not in text and "modules_in_pack" not in text


@pytest.mark.supporting("tek eşleme sözlüğü: tüm tohum alanları + motorun eksik-veri adları Türkçe")
def test_every_catalog_field_and_engine_missing_name_has_a_turkish_label():
    from pathlib import Path

    seed = json.loads(
        (Path(__file__).parents[2] / "src/app/seed_data/catalog.json").read_text(encoding="utf8")
    )
    keys = {k for row in seed["devices"] + seed["products"] for k in (row["specs"] or {})}
    assert not keys - set(FIELD_LABELS), keys - set(FIELD_LABELS)
    for name in (
        "device.storage_slots.interface",
        "device.bios_version_installed",
        "device_cpu_support.min_bios_version",
        "product.power_connectors",
        "device.psu_pcie_connectors",
    ):
        assert field_label(name) != name and not ENGLISH.search(field_label(name)), name
    assert field_label("product.modules_in_pack") == "Ürün: Paketteki modül sayısı"
    assert field_label("bilinmeyen_alan") == "bilinmeyen_alan"  # sözlükte yoksa uydurulmaz
    assert (
        localize("Eksik bilgi: device.ram_slots_total") == "Eksik bilgi: Cihaz: Toplam RAM yuvası"
    )
    assert localize("32 GB RAM uyumlu.") == "32 GB RAM uyumlu."  # düz metne dokunmaz


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-13")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("HP ProBook 445 G9", "DEV-01"),
        ("hp probook 445 g9", "DEV-01"),
        ("HP ProBook 445 G9 için 32 GB RAM", "DEV-01"),
        ("hp-probook-445-g9", "DEV-01"),
        ("Lenovo ThinkPad E14 Gen 5", "DEV-09"),
        ("thinkpad x1 carbon gen 11", "DEV-05"),
        ("Lenovo LOQ 15IRX9", "DEV-02"),
        ("EliteBook 840 G10", "DEV-03"),
    ],
)
def test_partial_device_name_is_resolved_by_normalized_tokens(ai, text, code):
    with ai.app.state.session_factory() as db:
        device = catalog.resolve_device(db, text)
    assert device is not None and device.code == code


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-13")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    "text",
    [
        "ThinkPad E14",  # DEV-09 ve DEV-10: belirsiz -> eşleşme yok (emin değilim)
        "ThinkPad",  # yalnız marka/seri: eşleşme sayılmaz
        "HP",
        "Corsair XYZ-9999",
        "Dell XPS 13 9310",
        "",
        "  ",
    ],
)
def test_ambiguous_or_unknown_device_name_stays_unresolved(ai, text):
    with ai.app.state.session_factory() as db:
        assert catalog.resolve_device(db, text) is None


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-12", "FR-13")
@pytest.mark.level("system")
def test_partial_device_name_in_ai_query_finds_device_end_to_end(app, seeded_session, csrf_from):
    app.state.llm = RulesClient()
    page = ask(
        seeded_session("CUSTOMER", 2), csrf_from, "HP ProBook 445 G9 için 32 GB RAM istiyorum"
    )
    text = visible_text(page.text)
    assert "Cihaz modeli bulunamadı" not in text and "PRD-" in text
    ambiguous = ask(seeded_session("CUSTOMER", 2), csrf_from, "ThinkPad E14 için 32 GB RAM")
    assert "Cihaz modeli bulunamadı" in visible_text(ambiguous.text)  # belirsiz: seçtirilir
