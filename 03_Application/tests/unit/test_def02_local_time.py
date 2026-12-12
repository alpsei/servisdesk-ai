"""DEF-02 (Issue #8): ekranda saatler Europe/Istanbul, GG.AA.YYYY SS:DD."""

from datetime import UTC, datetime

import pytest

from app.services import clock


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-17")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-02 / Issue #8 regresyonu")
@pytest.mark.parametrize(
    "iso, expected",
    [
        ("2027-01-10T07:05:00+00:00", "10.01.2027 10:05"),
        ("2026-12-31T22:30:59+00:00", "01.01.2027 01:30"),  # gün sınırını aşar
        ("2026-07-01T00:00:00+00:00", "01.07.2026 03:00"),  # Türkiye'de yaz saati yok (+03)
        ("2027-01-10T10:05:00+03:00", "10.01.2027 10:05"),  # ofsetli girdi
    ],
)
def test_format_local_converts_utc_to_istanbul(iso, expected):
    assert clock.format_local(iso) == expected


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-17")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-02 / Issue #8 regresyonu")
def test_format_local_handles_empty_and_garbage_without_crashing():
    assert clock.format_local(None) == "—"
    assert clock.format_local("") == "—"
    assert clock.format_local("dün akşam") == "dün akşam"  # çözülemeyen değer olduğu gibi


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-17")
@pytest.mark.level("unit")
@pytest.mark.supporting("DEF-02 / Issue #8 regresyonu")
def test_naive_timestamp_is_treated_as_utc():
    assert clock.format_local("2027-01-10T07:05:00") == "10.01.2027 10:05"
    assert datetime(2027, 1, 10, 7, 5, tzinfo=UTC).tzinfo is UTC
