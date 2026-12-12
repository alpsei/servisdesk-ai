"""TC-U-01..06: teklif hesabı, para dönüşümü ve girdi sınırları (sentetik veri)."""

from decimal import Decimal

import pytest

from app.domain.errors import MoneyError, ValidationError
from app.domain.money import format_tl, tl_to_kurus
from app.domain.pricing import QuoteLine, calculate_quote


def final_of(subtotal_kurus: int, discount_bp: int) -> int:
    """Ara toplamı tek bir 1 adetlik satırla verir (işçilik 0)."""
    return calculate_quote([QuoteLine(subtotal_kurus, 1)], 0, discount_bp).final_kurus


@pytest.mark.tc("TC-U-01")
@pytest.mark.req("FR-06")
@pytest.mark.level("unit")
def test_golden_example_2x750_plus_500_labor_10_percent():
    totals = calculate_quote([QuoteLine(tl_to_kurus("750,00"), 2)], tl_to_kurus("500,00"), 1000)
    assert totals.parts_kurus == 150_000
    assert totals.subtotal_kurus == 200_000
    assert totals.final_kurus == 190_000  # KONTROLLÜ BAŞARISIZLIK: CI kırmızı görünsün diye bilerek bozuldu
    assert totals.discount_kurus == 20_000
    assert format_tl(totals.parts_kurus) == "1.500,00 TL"
    assert format_tl(totals.subtotal_kurus) == "2.000,00 TL"
    assert format_tl(totals.final_kurus) == "1.800,00 TL"
    assert format_tl(1_234_567) == "12.345,67 TL"  # biçim: nokta binlik, virgül ondalık


@pytest.mark.tc("TC-U-02")
@pytest.mark.req("FR-06")
@pytest.mark.level("unit")
def test_half_kurus_rounds_up():
    # (ara kr, indirim bp, beklenen kr): 4,5→5  13,5→14  8,4→8  17,5→18
    for subtotal, bp, expected in [(5, 1000, 5), (15, 1000, 14), (12, 3000, 8), (25, 3000, 18)]:
        result = final_of(subtotal, bp)
        assert result == expected
        assert type(result) is int
    assert final_of(tl_to_kurus("0,05"), 1000) == 5  # 0,05 TL %10 → 0,05 TL


@pytest.mark.tc("TC-U-03")
@pytest.mark.req("FR-06", "BR-03")
@pytest.mark.level("unit")
def test_discount_bounds_zero_to_thirty_percent():
    for bp in (0, 1, 2999, 3000):
        assert final_of(10_000, bp) >= 0
    for bp in (-1, 3001, 3100):
        with pytest.raises(ValidationError, match="İndirim"):
            final_of(10_000, bp)
    with pytest.raises(ValidationError):
        final_of(10_000, 10.5)  # float basis point reddedilir


@pytest.mark.tc("TC-U-04")
@pytest.mark.req("FR-06", "BR-02")
@pytest.mark.level("unit")
def test_negative_price_and_labor_rejected_zero_accepted():
    for ok in (0, 1):
        assert calculate_quote([QuoteLine(ok, 1)], 0, 0).parts_kurus == ok
        assert calculate_quote([], ok, 0).labor_kurus == ok
    with pytest.raises(ValidationError, match="Parça fiyatı"):
        calculate_quote([QuoteLine(-1, 1)], 0, 0)
    with pytest.raises(ValidationError, match="İşçilik"):
        calculate_quote([], -1, 0)

    # TL girdisi kuruşa çevrilirken: kabul ve red biçimleri
    assert tl_to_kurus("0,01") == 1
    assert tl_to_kurus("1250.50") == 125_050
    assert tl_to_kurus(750) == 75_000
    for bad in ("-0,01", "1.250,50", "1,234", "1.250", "abc", "", "1,"):
        with pytest.raises(MoneyError):
            tl_to_kurus(bad)
    assert tl_to_kurus(Decimal("12.50")) == 1250
    for bad_decimal in (Decimal("-1"), Decimal("1.005"), Decimal("NaN")):
        with pytest.raises(MoneyError):
            tl_to_kurus(bad_decimal)
    for bad_other in (-1, None, [1]):
        with pytest.raises(MoneyError):
            tl_to_kurus(bad_other)
    assert format_tl(-150) == "-1,50 TL" and format_tl(0) == "0,00 TL"
    with pytest.raises(MoneyError):
        format_tl(1.5)
    for bad_type in (12.5, True):
        with pytest.raises(MoneyError, match="float"):
            tl_to_kurus(bad_type)


@pytest.mark.tc("TC-U-05")
@pytest.mark.req("FR-06")
@pytest.mark.level("unit")
def test_quantity_must_be_positive_integer():
    for qty in (1, 2):
        assert calculate_quote([QuoteLine(100, qty)], 0, 0).parts_kurus == 100 * qty
    for qty in (-1, 0, 1.5):
        with pytest.raises(ValidationError, match="Adet"):
            calculate_quote([QuoteLine(100, qty)], 0, 0)


@pytest.mark.tc("TC-U-06")
@pytest.mark.req("FR-06")
@pytest.mark.level("unit")
def test_quote_without_parts_is_labor_only():
    assert calculate_quote([], 50_000, 0).final_kurus == 50_000
    assert calculate_quote([], 50_000, 1000).final_kurus == 45_000
