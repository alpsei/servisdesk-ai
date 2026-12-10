"""TC-U-25: parola hash'i ve geçici parola özellikleri."""

import re

import pytest

from app.security import generate_temp_password, hash_password, verify_password

PLAIN = "ornek-parola-123"  # yalnız bu testte kullanılan sentetik değer


@pytest.mark.tc("TC-U-25")
@pytest.mark.req("FR-01", "NFR-02")
@pytest.mark.level("unit")
def test_password_hash_and_temporary_password_properties():
    # 1) hash açık metin değildir ve argon2id biçimindedir
    hashed = hash_password(PLAIN)
    assert hashed != PLAIN
    assert PLAIN not in hashed
    assert hashed.startswith("$argon2id$")

    # 2) doğru parola kabul, yanlış parola ve bozuk hash red
    assert verify_password(hashed, PLAIN) is True
    assert verify_password(hashed, PLAIN + "x") is False
    assert verify_password("bozuk-hash", PLAIN) is False

    # 3) aynı parolanın hash'i her seferinde farklı (rastgele tuz)
    assert hash_password(PLAIN) != hashed

    # 4) geçici parola: >= 12 karakter, harf ve rakam içerir
    temp = generate_temp_password()
    assert len(temp) >= 12
    assert re.search(r"[a-z]", temp) and re.search(r"[A-Z]", temp) and re.search(r"\d", temp)
    assert temp.isalnum()

    # 5) iki üretim birbirinden farklı
    assert temp != generate_temp_password()
