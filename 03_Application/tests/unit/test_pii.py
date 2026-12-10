"""TC-U-27: kişisel veri maskeleme."""

import pytest

from app.domain.pii import redact


@pytest.mark.tc("TC-U-27")
@pytest.mark.req("FR-11")
@pytest.mark.level("unit")
def test_pii_redaction_masks_phone_email_id_and_known_names():
    names = ["Ahmet Yılmaz", "Ahmet", "Yılmaz"]
    text = (
        "Ahmet Yılmaz (ahmet.y@example.com) 0532 123 45 67 numarasından aradı, kimlik 12345678901."
    )
    cleaned = redact(text, names)
    for secret in ("Ahmet", "Yılmaz", "example.com", "123 45 67", "12345678901"):
        assert secret not in cleaned
    assert cleaned.count("[AD]") == 1 and "[E-POSTA]" in cleaned
    assert "[TELEFON]" in cleaned and "[KIMLIK]" in cleaned

    for phone in ("0532 123 45 67", "+90 532 123 45 67", "05321234567", "532-123-45-67"):
        assert redact(f"Beni ara: {phone}") == "Beni ara: [TELEFON]", phone
    assert (
        redact("AHMET yılmaz geldi", ["Ahmet Yılmaz"]) == "[AD] geldi"
    )  # büyük/küçük harf duyarsız

    plain = "Ekran titriyor, 16 GB DDR4 SO-DIMM PRD-01 5.000,00 TL bütçe, 2 adet."
    assert redact(plain, names) == plain  # kişisel veri yok → değişmez
