"""TC-U-26: takip numarası biçimi, günlük sıra, benzersizlik ve eşzamanlı üretim."""

import threading
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.domain.errors import ValidationError
from app.domain.tracking import format_tracking_no, is_tracking_no, next_tracking_no
from app.models import ServiceRequest

DAY = date(2026, 12, 11)


@pytest.mark.tc("TC-U-26")
@pytest.mark.req("FR-03")
@pytest.mark.level("unit")
def test_tracking_number_format_sequence_uniqueness_and_concurrency(flow):
    # saf kısım: biçim ve art arda 100 numara
    assert format_tracking_no(DAY, 7) == "SRV-20261211-00007"
    numbers, last = [], None
    for _ in range(100):
        last = next_tracking_no(DAY, last)
        numbers.append(last)
    assert (
        len(set(numbers)) == 100
        and numbers[0].endswith("-00001")
        and numbers[-1].endswith("-00100")
    )
    assert all(is_tracking_no(n) for n in numbers)
    assert (
        next_tracking_no(date(2026, 12, 12), None) == "SRV-20261212-00001"
    )  # yeni gün 1'den başlar
    for bad in ("", "SRV-2026121-00001", "srv-20261211-00001", "SRV-20261211-1", "x"):
        assert not is_tracking_no(bad)
    with pytest.raises(ValidationError):
        format_tracking_no(DAY, 0)
    with pytest.raises(ValidationError):
        format_tracking_no(DAY, 100_000)
    with pytest.raises(ValidationError):
        next_tracking_no(date(2026, 12, 12), "SRV-20261211-00005")  # başka güne ait son numara

    # veritabanı kısmı: art arda kayıtlar benzersiz ve ardışık
    first = flow.create()
    second = flow.create()
    assert first.tracking_no != second.tracking_no
    assert int(second.tracking_no[-5:]) == int(first.tracking_no[-5:]) + 1

    # çakışma zorlama: aynı numaralı ikinci satır UNIQUE ile reddedilir
    with flow.app.state.session_factory() as db:
        original = db.query(ServiceRequest).filter_by(tracking_no=first.tracking_no).one()
        db.add(
            ServiceRequest(
                tracking_no=first.tracking_no,
                customer_id=original.customer_id,
                device_type="laptop",
                brand="x",
                model="y",
                fault_description="Aynı numara denemesi",
                status="RECEIVED",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()

    # eşzamanlı üretim: 8 iş parçacığı aynı anda kayıt açar; çakışma ve hata yok
    results, errors = [], []

    def worker():
        try:
            results.append(flow.create().tracking_no)
        except Exception as exc:  # noqa: BLE001 - testte hataları toplamak için
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert len(results) == 8 and len(set(results)) == 8
