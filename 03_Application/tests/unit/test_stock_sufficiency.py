"""TC-U-21 boşluğu (CR-01 / UAT TC-A-06): stok < gereken adet ise ürün 'Uygun' olamaz.

Eski DT-3 satırları F1/F2 ("stoklu istenmedi → stok yalnız gösterilir") hatalıydı; stok
yeterliliği, kullanıcı "stokta olanlar" demese de her zaman uygunluk koşuludur (AC-10.3).
"""

import pytest

from app.domain.compat.filters import ListingStatus, filter_status
from app.domain.compat.planner import CatalogProduct, plan

L, ES = ListingStatus.LISTED, ListingStatus.EXCLUDED_STOCK
RAM_DEVICE = {
    "ram_generation": "DDR4",
    "ram_form_factor": "SO-DIMM",
    "ram_slots_total": 2,
    "ram_soldered_gb": 0,
    "ram_max_gb": 32,
    "cfg_ram_installed_gb": 0,
    "cfg_ram_slots_free": 2,
}


def ram_product(n, price, stock):
    specs = {
        "ram_generation": "DDR4",
        "ram_form_factor": "SO-DIMM",
        "module_capacity_gb": 16,
        "modules_in_pack": 1,
    }
    return CatalogProduct(n, f"SYN-{n}", "RAM", price, stock, specs)


def statuses(result):
    return {item.code: item.status for item in result.items}


@pytest.mark.tc("TC-U-21")
@pytest.mark.req("FR-14")
@pytest.mark.level("unit")
@pytest.mark.parametrize(
    ("stock", "qty", "expected"),
    [(2, 2, L), (3, 2, L), (1, 2, ES), (0, 2, ES), (0, 1, ES), (1, 1, L)],
    ids=["stok=adet", "stok>adet", "stok=adet-1", "stok=0 (2 adet)", "stok=0 (1 adet)", "1/1"],
)
def test_filter_status_always_checks_stock_against_quantity(stock, qty, expected):
    assert filter_status(100, stock, qty) is expected  # stoklu-istendi bayrağı OLMADAN
    assert filter_status(100, stock, qty, 200) is expected  # bütçe içinde de aynı


@pytest.mark.tc("TC-U-21")
@pytest.mark.req("FR-14")
@pytest.mark.level("unit")
def test_plan_ram_two_packs_needed_boundaries_without_stock_flag():
    """32 GB hedef, 16 GB modül → 2 paket gerekir (UAT: PRD-04 stok 1)."""
    products = [
        ram_product(1, 240_000, stock=2),  # stok = adet
        ram_product(2, 240_000, stock=1),  # stok = adet-1
        ram_product(3, 240_000, stock=0),  # stok yok
        ram_product(4, 240_000, stock=9),  # stok > adet
    ]
    result = plan("RAM", RAM_DEVICE, products, target_gb=32, budget_kurus=500_000)
    assert statuses(result) == {"SYN-1": L, "SYN-2": ES, "SYN-3": ES, "SYN-4": L}
    assert result.summary.name == "OK"
    only_short = plan("RAM", RAM_DEVICE, [products[1]], target_gb=32)
    assert statuses(only_short) == {"SYN-2": ES}
    assert only_short.summary.name == "NO_SUITABLE_PRODUCT"  # yetersiz stok öneri üretmez
