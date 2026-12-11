"""Katalog araması ve 24 AI sorgusunun kurallarla doğrulanabilen kısmı (QA_STRATEGY §14).

Sorgu -> yapılandırılmış niyet dönüşümü LLM işidir; burada niyet testte elle verilir
(`INTENTS`). Beklenen sonuç motor çıktısından türetilmez:
  * yaml'da `beklenen_karar` ve DOLU `beklenen_urun_kodlari` varsa onlar,
  * yaml'da TODO ise ARCHITECTURE §5.4 / AC-09.1, AC-10.2, AC-10.3 belgelerindeki elle yazılmış
    değerler, ürün özelliği koşulları ise catalog.json'daki ham veri kullanılır.
Not: queries.yaml'da `mutlaka_icermeli` / `kesinlikle_icermemeli` alanları YOKTUR.
"""

import json
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select

from app.domain.compat.filters import ListingStatus
from app.domain.compat.planner import PlanSummary
from app.domain.errors import DomainError, ValidationError
from app.models import User
from app.services import catalog
from app.services.catalog import list_products, search_hardware
from app.services.errors import ForbiddenError

QUERIES = yaml.safe_load(
    (
        Path(__file__).resolve().parents[3] / "02_Test_Planning" / "Test_Data" / "queries.yaml"
    ).read_text(encoding="utf-8")
)["queries"]
BY_ID = {q["id"]: q for q in QUERIES}
RAW = json.loads(
    Path(catalog.__file__)
    .resolve()
    .parents[1]
    .joinpath("seed_data", "catalog.json")
    .read_text(encoding="utf-8")
)
SPEC = {p["code"]: p["specs"] for p in RAW["products"]}

ADMIN = User(id=1, role="ADMIN")
CUSTOMER = User(id=2, role="CUSTOMER")


@pytest.fixture
def db(app, seeded):
    with app.state.session_factory() as session:
        yield session


def find(db, **kw):
    return search_hardware(db, ADMIN, **kw)


def listed(result):
    return {r.item.code for r in result.listed}


def statuses(result):
    return {
        r.item.code: r.item.status for r in (*result.listed, *result.uncertain, *result.excluded)
    }


# ----------------------------------------------------------------------------- belge değerleri
@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-13", "FR-14", "BR-11")
@pytest.mark.level("integration")
@pytest.mark.partial(
    "LLM/niyet çıkarımı adımı yok (niyet elle verildi); yalnız kurallar + gerçek DB"
)
def test_ram_32gb_scenario_matches_documented_ac_values(db):
    """AC-09.1: DEV-01, hedef 32 GB → PRD-01×2 = 5.000,00 TL ve PRD-13 kit×1 = 4.900,00 TL."""
    result = find(db, device_code="DEV-01", category="RAM", target_gb_text="32")
    rows = {r.item.code: r.item for r in result.listed}
    assert rows["PRD-01"].packs == 2 and rows["PRD-01"].total_kurus == 500_000
    assert rows["PRD-13"].packs == 1 and rows["PRD-13"].total_kurus == 490_000
    assert rows["PRD-03"].total_kurus == 500_100  # 5.001,00 TL


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-14", "BR-11")
@pytest.mark.level("integration")
@pytest.mark.partial("LLM/niyet çıkarımı adımı yok; yalnız kurallar + gerçek DB")
def test_budget_boundary_equal_accepted_one_kurus_over_rejected(db):
    """AC-10.2: 5.000,00 TL bütçede PRD-01 (=) listelenir, PRD-03 (5.001,00) elenir."""
    result = find(db, device_code="DEV-01", category="RAM", target_gb_text="32", budget_text="5000")
    assert "PRD-01" in listed(result) and "PRD-03" not in listed(result)
    assert statuses(result)["PRD-03"] is ListingStatus.EXCLUDED_BUDGET
    row = next(r for r in result.excluded if r.item.code == "PRD-03")
    assert any("5.001,00 TL" in t and "5.000,00 TL" in t for t in row.reasons)  # neden yazılı
    one_less = find(
        db, device_code="DEV-01", category="RAM", target_gb_text="32", budget_text="4999,99"
    )
    assert "PRD-01" not in listed(one_less)


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-14")
@pytest.mark.level("integration")
@pytest.mark.partial("LLM/niyet çıkarımı adımı yok; yalnız kurallar + gerçek DB")
def test_in_stock_only_excludes_insufficient_stock_with_reason(db):
    """AC-10.3: PRD-04 stok 1; 2 adet gerekir → 'stokta olan' isteğinde elenir."""
    result = find(db, device_code="DEV-01", category="RAM", target_gb_text="32", in_stock_only=True)
    assert statuses(result)["PRD-04"] is ListingStatus.EXCLUDED_STOCK
    row = next(r for r in result.excluded if r.item.code == "PRD-04")
    assert any("stokta 1" in t for t in row.reasons)
    without = find(db, device_code="DEV-01", category="RAM", target_gb_text="32")
    assert "PRD-04" in listed(without)  # filtre yoksa yalnız bilgi


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-10", "FR-13", "BR-13")
@pytest.mark.level("integration")
@pytest.mark.partial("LLM/niyet çıkarımı adımı yok; yalnız kurallar + gerçek DB")
def test_uncertain_device_lists_products_separately_as_not_sure(db):
    result = find(db, device_code="DEV-10", category="RAM", target_gb_text="16")
    assert result.summary is PlanSummary.UNCERTAIN
    assert not result.listed and result.uncertain
    assert all(r.label == "Emin değilim" for r in result.uncertain)
    assert all(r.item.compat.missing_fields for r in result.uncertain)  # eksik alan gösterilir


# ----------------------------------------------------------------------------- girdi doğrulama
@pytest.mark.tc("TC-S-13")
@pytest.mark.req("FR-20")
@pytest.mark.level("integration")
@pytest.mark.partial("yalnız arama formu girdileri (servis kaydı girdileri başka testte)")
@pytest.mark.parametrize(
    "kwargs",
    [
        {"category": "OTHER"},
        {"category": "RAM"},  # RAM hedef GB'siz
        {"category": "RAM", "target_gb_text": "0"},
        {"category": "RAM", "target_gb_text": "-8"},
        {"category": "RAM", "target_gb_text": "3.5"},
        {"category": "RAM", "target_gb_text": "99999"},
        {"category": "CPU", "budget_text": "-1"},
        {"category": "CPU", "budget_text": "12,345"},
        {"category": "CPU", "budget_text": "abc"},
        {"category": "CPU", "mode": "sil"},
    ],
)
def test_invalid_search_inputs_are_rejected(db, kwargs):
    with pytest.raises(DomainError):
        find(db, device_code="DEV-01", **kwargs)


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-13", "AC-09.4")
@pytest.mark.level("integration")
@pytest.mark.partial("yalnız manuel/kural yolu; AI yolu yok")
def test_unknown_device_gives_choose_device_message_not_a_guess(db):
    result = find(db, device_code="XY-9999", category="RAM", target_gb_text="16")
    assert result.device is None and result.summary is PlanSummary.UNCERTAIN
    assert not result.listed and "cihaz modeli" in result.message.lower()


# ----------------------------------------------------------------------------- liste / arama
@pytest.mark.supporting("katalog listesi için ayrı TC yok; TC-S-08'in manuel arama kısmına yakın")
def test_product_search_is_turkish_case_insensitive_and_filters(db):
    brand = RAW["products"][0]["brand"]
    assert any(p.code == "PRD-01" for p in list_products(db, ADMIN, brand.upper()))
    assert {p.category for p in list_products(db, ADMIN, category="SSD")} == {"SSD"}
    assert all(p.stock > 0 for p in list_products(db, ADMIN, in_stock_only=True))
    assert len(list_products(db, ADMIN)) == 40
    with pytest.raises(ValidationError):
        list_products(db, ADMIN, category="HDD")


@pytest.mark.supporting("katalog yönetimi için ayrı TC yok")
def test_update_requires_admin_and_writes_audit(app, db):
    from app.models import CatalogAudit

    factory = app.state.write_session_factory
    for actor in (CUSTOMER, User(id=3, role="TECHNICIAN")):
        with pytest.raises(ForbiddenError):
            catalog.update_product(factory, actor, "PRD-01", "1", "1")
    entries = catalog.update_product(factory, ADMIN, "PRD-01", "2600,50", "9")
    assert [(e.field, e.old_value, e.new_value) for e in entries] == [
        ("price_kurus", 250_000, 260_050),
        ("stock", RAW["products"][0]["stock"], 9),
    ]
    assert catalog.update_product(factory, ADMIN, "PRD-01", "2600,50", "9") == []  # değişmedi
    assert len(db.scalars(select(CatalogAudit)).all()) == 2


# ----------------------------------------------------------------------------- 24 sorgu seti
# Niyetler elle yazıldı (LLM işi). Beklenen sonuçlar yaml / belge / ham veriden gelir.
RULE_VERIFIABLE = {
    "Q-01": dict(device_code="DEV-01", category="RAM", target_gb_text="32"),
    "Q-02": dict(device_code="DEV-02", category="SSD"),
    "Q-03": dict(device_code="DEV-06", category="CPU"),
    "Q-04": dict(device_code="DEV-06", category="GPU"),
    "Q-05": dict(device_code="DEV-01", category="RAM", target_gb_text="16"),
    "Q-06": dict(device_code="DEV-01", category="RAM", target_gb_text="64"),
    "Q-07": dict(device_code="DEV-04", category="SSD"),
    "Q-08": dict(device_code="DEV-08", category="GPU"),
    "Q-09": dict(device_code="DEV-10", category="RAM", target_gb_text="16"),
    "Q-11": dict(device_code="DEV-10", category="RAM", target_gb_text="16"),
    "Q-12": dict(device_code="DEV-01", category="RAM", target_gb_text="32", budget_text="5000"),
    "Q-14": dict(device_code="DEV-01", category="RAM", target_gb_text="32", budget_text="5000"),
    "Q-16": dict(device_code="DEV-01", category="RAM", target_gb_text="32", in_stock_only=True),
    "Q-17": dict(device_code="XY-9999", category="RAM", target_gb_text="16"),
}


def _products_where(**spec):
    return {c for c, s in SPEC.items() if all(s.get(k) == v for k, v in spec.items())}


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-11", "FR-12", "FR-13", "FR-14")
@pytest.mark.level("integration")
@pytest.mark.partial(
    "24 sorgunun yalnız kurallarla doğrulanabilen kısmı; LLM niyet/açıklama adımı yok"
)
@pytest.mark.parametrize("qid", sorted(RULE_VERIFIABLE))
def test_ai_query_set_rule_verifiable_subset(db, qid):
    query, result = BY_ID[qid], find(db, **RULE_VERIFIABLE[qid])
    decision, got = query["beklenen_karar"], listed(result)
    if qid in ("Q-03", "Q-04"):  # yaml'da elle yazılmış ürün listesi var
        assert got == set(query["beklenen_urun_kodlari"])
    elif qid == "Q-01":  # yaml kodları TODO: karar UYUMLU; cihaz DDR4 SO-DIMM
        assert got and all(
            SPEC[c]["ram_generation"] == "DDR4" and SPEC[c]["ram_form_factor"] == "SO-DIMM"
            for c in got
        )
    elif qid == "Q-02":  # karar UYUMLU; listelenenlerin hepsi NVMe olmalı
        assert got and all(SPEC[c]["ssd_interface"] == "NVMe" for c in got)
    elif qid == "Q-05":  # yaml: DDR5 ürün uyumlu listede OLMAMALI (cihaz DDR4)
        assert not got & _products_where(ram_generation="DDR5")
        assert all(
            statuses(result)[c] is ListingStatus.INCOMPATIBLE
            for c in _products_where(ram_generation="DDR5")
        )
    elif qid == "Q-06":  # 64 GB, cihaz azami 32 GB
        assert decision == "UYUMSUZ" and not got
    elif qid == "Q-07":  # DEV-04 yalnız SATA: NVMe ürün listelenmez
        assert not got & _products_where(ssd_interface="NVMe") and got
    elif qid == "Q-08":
        assert decision == "UYUMSUZ" and not got
    elif qid in ("Q-09", "Q-11", "Q-17"):
        assert decision == "BELIRSIZ" and not got and result.summary is PlanSummary.UNCERTAIN
    elif qid in ("Q-12", "Q-14"):  # AC-09.1 / AC-10.2 (belgedeki elle yazılmış değerler)
        assert {"PRD-01", "PRD-13"} <= got and "PRD-03" not in got
    elif qid == "Q-16":  # AC-10.3
        assert "PRD-01" in got and "PRD-04" not in got
    else:  # pragma: no cover
        raise AssertionError(qid)


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("integration")
@pytest.mark.partial("yalnız katalog arama kısmı; LLM yanıtında uydurma denetimi yok")
@pytest.mark.parametrize(
    "qid,name", [("Q-18", "ÖrnekMarka SuperRAM 99 GB"), ("Q-19", "ÖrnekMarka UltraSSD 20 TB")]
)
def test_ai_query_set_nonexistent_products_are_not_in_catalog(db, qid, name):
    assert BY_ID[qid]["beklenen_karar"] == "URUN_YOK"
    assert list_products(db, ADMIN, name) == []  # fiyat/stok uydurulacak kayıt yok


@pytest.mark.tc("TC-S-08")
@pytest.mark.req("FR-10", "FR-13", "BR-13")
@pytest.mark.level("integration")
@pytest.mark.partial("yalnız kural yolu (CPU, kurulu BIOS bilinmiyor); AI yolu yok")
def test_dev08_cpus_are_uncertain_because_installed_bios_is_unknown(db):
    """Excel: DEV-08 kurulu BIOS NULL, PRD-27/28/29 için min BIOS 2603 → BELİRSİZ (BR-13)."""
    dev08 = next(d for d in RAW["devices"] if d["code"] == "DEV-08")
    assert dev08["specs"]["bios_version_installed"] is None  # ham veri: bilinmiyor
    rows = [s for s in RAW["cpu_support"] if s["device"] == "DEV-08"]
    assert {r["product"] for r in rows} == {"PRD-27", "PRD-28", "PRD-29"}
    assert {r["min_bios_version"] for r in rows} == {"2603"}
    result = find(db, device_code="DEV-08", category="CPU")
    assert not result.listed and result.summary is PlanSummary.UNCERTAIN
    assert {r.item.code for r in result.uncertain} == {"PRD-27", "PRD-28", "PRD-29"}
    assert all("bios" in " ".join(r.item.compat.missing_fields).lower() for r in result.uncertain)
    # soket farklı olanlar belirsiz değil, uyumsuz
    assert statuses(result)["PRD-30"] is ListingStatus.INCOMPATIBLE


@pytest.mark.supporting("queries.yaml Q-10 etiketinin Excel verisiyle tutarlılık denetimi")
def test_q10_uncertain_label_is_consistent_with_catalog_table(db):
    """Q-10 (cihaz TODO): 'BELIRSIZ' etiketini üretebilecek bir masaüstü cihaz tabloda var mı?
    Motor çıktısından etiket türetilmez; yalnız ham veri koşulu denetlenir."""
    assert BY_ID["Q-10"]["beklenen_karar"] == "BELIRSIZ"
    unknown_bios_with_listed_min = {
        s["device"]
        for s in RAW["cpu_support"]
        if s["min_bios_version"]
        and next(d for d in RAW["devices"] if d["code"] == s["device"])["specs"][
            "bios_version_installed"
        ]
        is None
    }
    assert unknown_bios_with_listed_min == {"DEV-07", "DEV-08"}
