"""PR #2 bulgusu 4: Unicode rakamlar (Arapça-Hint, tam genişlik) ASCII değildir.

Python'da `\\d` ve `int()` bu rakamları kabul eder; girdi doğrulaması ve guard bunlarla
atlatılmamalıdır. Düzeltme: [0-9] (ASCII) ve guard/PII'da Unicode rakamların açıkça ele alınması.
"""

import pytest

from app.domain.compat.parsing import parse_bios, parse_pcie_gen
from app.domain.errors import MoneyError
from app.domain.guard import AllowedFacts, check_response
from app.domain.money import parse_display_tl, percent_to_bp, tl_to_kurus
from app.domain.pii import redact
from app.domain.tracking import is_tracking_no
from app.services import service_flow

ARABIC = "١٢٥٠"  # Arapça-Hint rakamları, 1250
FULLWIDTH = "１２５０"  # tam genişlik, 1250
BAD_NUMBERS = [ARABIC, FULLWIDTH, "12٥0", "١٢,٥", "١٢.٥٠", "१२५०"]
ALLOWED = AllowedFacts(
    product_ids=frozenset({"PRD-01"}),
    amounts_kurus=frozenset({125_000}),
    stock_counts=frozenset({5}),
    days=frozenset(),
)


@pytest.mark.tc("TC-U-04")
@pytest.mark.req("FR-06", "BR-02")
@pytest.mark.level("unit")
@pytest.mark.parametrize("bad", BAD_NUMBERS)
def test_money_rejects_non_ascii_digits(bad):
    with pytest.raises(MoneyError):
        tl_to_kurus(bad)
    with pytest.raises(MoneyError):
        percent_to_bp(bad)
    assert parse_display_tl(f"{bad} TL") is None
    assert tl_to_kurus("1250") == 125_000  # ASCII hâlâ kabul


@pytest.mark.tc("TC-U-24")
@pytest.mark.req("FR-12", "BR-12")
@pytest.mark.level("unit")
@pytest.mark.parametrize("bad", ["١٢٥٠ TL", "１２５０ ₺", "PRD-٠١", "Stokta ٧ adet var", "٣ gün"])
def test_guard_flags_non_ascii_digits_instead_of_missing_them(bad):
    """ASCII olmayan rakam guard'ın tutar/ID/stok desenlerini sessizce atlatmamalı."""
    assert [v.kind for v in check_response(f"PRD-01 için {bad}.", ALLOWED)] != []
    assert check_response("PRD-01 ürünü 1.250,00 TL, stokta 5 adet.", ALLOWED) == ()


@pytest.mark.tc("TC-U-27")
@pytest.mark.req("FR-11")
@pytest.mark.level("unit")
@pytest.mark.parametrize("phone", ["٠٥٣٢ ١٢٣ ٤٥ ٦٧", "０５３２ １２３ ４５ ６７", "05٣2 123 45 67"])
def test_pii_masks_phone_written_in_non_ascii_digits(phone):
    assert redact(f"Beni ara: {phone}") == "Beni ara: [TELEFON]"
    assert redact("kimlik ١٢٣٤٥٦٧٨٩٠١") == "kimlik [KIMLIK]"


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-01")
@pytest.mark.level("unit")
def test_tracking_number_rejects_non_ascii_digits():
    assert is_tracking_no("SRV-20261205-00001")
    assert not is_tracking_no("SRV-٢٠٢٦١٢٠٥-٠٠٠٠١")
    assert not is_tracking_no("SRV-２０２６１２０５-００００１")


@pytest.mark.tc("TC-U-17")
@pytest.mark.req("FR-12", "BR-11")
@pytest.mark.level("unit")
def test_bios_and_pcie_parsers_treat_non_ascii_digits_as_unknown():
    assert parse_bios("٢٦٠٣") is None and parse_bios("2603") is not None
    assert parse_pcie_gen("٤.٠") is None and parse_pcie_gen("4.0") is not None


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-01")
@pytest.mark.level("unit")
def test_customer_phone_pattern_rejects_non_ascii_digits():
    assert service_flow._PHONE.fullmatch("0532 123 45 67")
    assert not service_flow._PHONE.fullmatch("٠٥٣٢ ١٢٣ ٤٥ ٦٧")
