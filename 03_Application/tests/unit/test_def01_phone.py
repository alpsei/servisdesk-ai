"""DEF-01 (Issue #7): telefon en az bir rakam içermeli; yalnız ayraç karakterleri reddedilir."""

import pytest

from app.domain.errors import ValidationError
from app.services import service_flow
from app.services.service_flow import NewCustomer


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-01")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-01 / Issue #7 regresyonu")
@pytest.mark.parametrize("phone", ["-------", "( ) - ( )", "+ - +", "       "])
def test_phone_without_digits_is_rejected_with_clear_message(flow, phone):
    before = flow.counts()
    with pytest.raises(ValidationError):
        service_flow.create_request(
            flow.factory,
            flow.staff,
            NewCustomer("Test", "Müşteri", phone, "def01@example.com"),
            service_flow.DeviceInfo("laptop", "Marka", "Model", "SN-001"),
            "Ekran açılmıyor, siyah kalıyor",
            "2027-01-15",
        )
    assert flow.counts() == before  # kısmi kayıt yok


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-01")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-01 / Issue #7 regresyonu")
def test_phone_digit_message_is_descriptive(flow):
    with pytest.raises(ValidationError, match="rakam"):
        service_flow.create_request(
            flow.factory,
            flow.staff,
            NewCustomer("Test", "Müşteri", "-------", "def01b@example.com"),
            service_flow.DeviceInfo("laptop", "Marka", "Model", "SN-001"),
            "Ekran açılmıyor, siyah kalıyor",
            "2027-01-15",
        )


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-01")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-01 / Issue #7 regresyonu")
@pytest.mark.parametrize("phone", ["0532 123 45 67", "+90 (532) 123-45-67", "5321234567"])
def test_valid_phone_still_accepted(flow, phone):
    record = service_flow.create_request(
        flow.factory,
        flow.staff,
        NewCustomer("Test", "Müşteri", phone, f"{abs(hash(phone))}@example.com"),
        service_flow.DeviceInfo("laptop", "Marka", "Model", "SN-001"),
        "Ekran açılmıyor, siyah kalıyor",
        "2027-01-15",
    )
    assert record.tracking_no.startswith("SRV-")
