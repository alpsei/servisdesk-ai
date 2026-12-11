"""TC-U-07 (arıza metni) ve TC-U-12 (stok sınırları)."""

import pytest

from app.domain.errors import StockError, ValidationError
from app.domain.stock import deduct
from app.domain.validation import validate_fault_description


@pytest.mark.tc("TC-U-07")
@pytest.mark.req("FR-03", "BR-01")
@pytest.mark.level("unit")
def test_fault_description_length_and_trimming():
    for length in (10, 11, 499, 500):
        assert len(validate_fault_description("a" * length)) == length
    for length in (0, 9, 501):
        with pytest.raises(ValidationError, match="10-500"):
            validate_fault_description("a" * length)
    assert len("Açılmıyor") == 9
    with pytest.raises(ValidationError):
        validate_fault_description("Açılmıyor")
    with pytest.raises(ValidationError):
        validate_fault_description(" " * 10)  # kırpınca 0 karakter
    with pytest.raises(ValidationError):
        validate_fault_description("  Açılmıyor  ")  # kırpınca 9 karakter
    assert validate_fault_description("  " + "a" * 10 + "  ") == "a" * 10  # kırpılmış döner
    html = "Ekran <b>titriyor</b> ğüşiöç"
    assert validate_fault_description(html) == html  # kabul; kaçırma görüntülemede (şablon)


@pytest.mark.tc("TC-U-12")
@pytest.mark.req("FR-09", "BR-07")
@pytest.mark.level("unit")
def test_stock_never_goes_negative():
    assert deduct(5, 4) == 1
    assert deduct(5, 5) == 0
    for stock, qty in [(5, 6), (0, 1), (1, 2)]:
        with pytest.raises(StockError, match="Yetersiz stok"):
            deduct(stock, qty)
    with pytest.raises(ValidationError):
        deduct(5, 0)
    with pytest.raises(ValidationError):
        deduct(-1, 1)
