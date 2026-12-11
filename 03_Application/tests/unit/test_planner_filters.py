"""TC-U-20 (bütçe), TC-U-21 (stok, DT-3) ve planlayıcı özetleri (sentetik katalog)."""

import pytest

from app.domain.compat.filters import ListingStatus, filter_status, has_stock, within_budget
from app.domain.compat.planner import CatalogProduct, PlanSummary, plan
from app.domain.money import tl_to_kurus

L, EB, ES = ListingStatus.LISTED, ListingStatus.EXCLUDED_BUDGET, ListingStatus.EXCLUDED_STOCK
SSD_DEVICE = {"storage_slots": [{"interface": "NVMe", "form_factors": ["M.2 2280"], "m2_key": "M"}]}
RAM_DEVICE = {
    "ram_generation": "DDR4",
    "ram_form_factor": "SO-DIMM",
    "ram_slots_total": 2,
    "ram_soldered_gb": 0,
    "ram_max_gb": 32,
    "cfg_ram_installed_gb": 0,
    "cfg_ram_slots_free": 2,
}


def ssd_product(n, price, stock=5, **specs):
    base = {"ssd_interface": "NVMe", "ssd_form_factor": "M.2 2280", "ssd_m2_key": "M"}
    return CatalogProduct(n, f"SYN-{n}", "SSD", price, stock, {**base, **specs})


def ram_product(n, price, stock=5, generation="DDR4", per_pack=1, capacity=16):
    specs = {
        "ram_generation": generation,
        "ram_form_factor": "SO-DIMM",
        "module_capacity_gb": capacity,
        "modules_in_pack": per_pack,
    }
    return CatalogProduct(n, f"SYN-{n}", "RAM", price, stock, specs)


def statuses(result):
    return {item.code: item.status for item in result.items}


@pytest.mark.tc("TC-U-20")
@pytest.mark.req("FR-14", "BR-11")
@pytest.mark.level("unit")
def test_budget_boundary_equal_accepted_one_kurus_over_rejected():
    budget = tl_to_kurus("5000,00")
    assert budget == 500_000
    for total, expected in [(499_999, True), (500_000, True), (500_001, False), (500_100, False)]:
        assert within_budget(total, budget) is expected
    assert within_budget(10**9, None) is True  # bütçe verilmediyse sınır yok

    products = [
        ssd_product(i, price) for i, price in enumerate((499_999, 500_000, 500_001, 500_100))
    ]
    result = plan("SSD", SSD_DEVICE, products, budget_kurus=budget)
    assert statuses(result) == {"SYN-0": L, "SYN-1": L, "SYN-2": EB, "SYN-3": EB}
    assert result.summary is PlanSummary.OK

    # önce bütçe, sonra stok: iki koşul da sağlanmıyorsa neden bütçedir
    both_fail = plan(
        "SSD",
        SSD_DEVICE,
        [ssd_product(9, 600_000, stock=0)],
        budget_kurus=budget,
        in_stock_only=True,
    )
    assert statuses(both_fail) == {"SYN-9": EB}
    with pytest.raises(ValueError):
        plan("SSD", SSD_DEVICE, [], budget_kurus=-1)

    # RAM kombinasyonu: paket adedi × birim fiyat; kit paket başına (AC-10.2 biçiminde)
    products = [
        ram_product(1, 250_000),  # 2 paket = 500.000 → bütçeye eşit
        ram_product(2, 490_000, per_pack=2),  # kit: 1 paket = 490.000
        ram_product(3, 250_050),  # 2 paket = 500.100 → bütçeyi aşar
    ]
    ram = plan("RAM", RAM_DEVICE, products, target_gb=32, budget_kurus=budget)
    assert statuses(ram) == {"SYN-1": L, "SYN-2": L, "SYN-3": EB}
    assert [(i.code, i.packs, i.total_kurus) for i in ram.items[:2]] == [
        ("SYN-2", 1, 490_000),
        ("SYN-1", 2, 500_000),
    ]  # listelenenler ucuzdan pahalıya


@pytest.mark.tc("TC-U-21")
@pytest.mark.req("FR-14")
@pytest.mark.level("unit")
def test_stock_filter_and_dt3_rules_f1_to_f8_and_summaries():
    for stock, qty, expected in [(1, 1, True), (1, 2, False), (2, 2, True)]:
        assert has_stock(stock, qty) is expected

    # DT-3: (bütçe, toplam, stoklu istendi, stok, adet) → durum; F1–F7 yalnız UYUMLU adaylar içindir
    f = filter_status
    assert f(100, 0, 1, None, False) is L  # F1 (stok yalnız gösterilir)
    assert f(100, 0, 1, 200, False) is L  # F2
    assert f(300, 9, 1, 200, False) is EB  # F3
    assert f(100, 1, 1, None, True) is L  # F4
    assert f(100, 0, 1, None, True) is ES  # F5
    assert f(100, 1, 1, 200, True) is L  # F6
    assert f(100, 0, 1, 200, True) is ES  # F7

    # F8: uyumsuz/belirsiz aday listelenmez; özetler
    products = [
        ssd_product(1, 100),
        ssd_product(2, 100, ssd_interface="SATA"),
        ssd_product(3, 100, ssd_interface=None),
    ]
    mixed = plan("SSD", SSD_DEVICE, products)
    assert statuses(mixed) == {
        "SYN-1": L,
        "SYN-2": ListingStatus.INCOMPATIBLE,
        "SYN-3": ListingStatus.UNCERTAIN,
    }
    assert mixed.summary is PlanSummary.OK
    assert plan("SSD", SSD_DEVICE, [products[1]]).summary is PlanSummary.NO_SUITABLE_PRODUCT
    assert plan("SSD", SSD_DEVICE, [products[2]]).summary is PlanSummary.UNCERTAIN
    assert plan("SSD", SSD_DEVICE, []).summary is PlanSummary.NO_PRODUCT_IN_CATALOG
    assert plan("SSD", SSD_DEVICE, [ram_product(7, 1)]).summary is PlanSummary.NO_PRODUCT_IN_CATALOG
    assert plan("SSD", None, products).summary is PlanSummary.UNCERTAIN  # cihaz seçilmemiş

    # AC-10.3: stok 1, 2 paket gerekir → elenir
    ram = plan(
        "RAM",
        RAM_DEVICE,
        [ram_product(1, 240_000, stock=1), ram_product(2, 240_000, stock=2)],
        target_gb=32,
        in_stock_only=True,
    )
    assert statuses(ram) == {"SYN-1": ES, "SYN-2": L}

    # RAM: nesil uyumsuz, hedefe tam ulaşılamıyor (24 GB, 16 GB modüller), cihaz bilgisi eksik
    odd = plan(
        "RAM", RAM_DEVICE, [ram_product(1, 1), ram_product(2, 1, generation="DDR5")], target_gb=24
    )
    assert statuses(odd) == {
        "SYN-1": ListingStatus.NO_COMBINATION,
        "SYN-2": ListingStatus.INCOMPATIBLE,
    }
    assert odd.summary is PlanSummary.NO_SUITABLE_PRODUCT
    unknown = plan(
        "RAM", {**RAM_DEVICE, "ram_soldered_gb": None}, [ram_product(1, 1)], target_gb=32
    )
    assert statuses(unknown) == {"SYN-1": ListingStatus.UNCERTAIN}
    with pytest.raises(ValueError):
        plan("RAM", RAM_DEVICE, [ram_product(1, 1)])  # hedef GB zorunlu
