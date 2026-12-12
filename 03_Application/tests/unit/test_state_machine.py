"""TC-U-08..11: durum makinesi (64 çift), terminal kilit ve teslim/iade karar tablosu DT-1."""

import pytest

from app.domain.errors import TransitionError
from app.domain.state_machine import Status, TransitionContext, assert_editable, check_transition

ORDER = [
    "RECEIVED",
    "DIAGNOSING",
    "AWAITING_APPROVAL",
    "APPROVED",
    "IN_REPAIR",
    "READY",
    "DELIVERED",
    "RETURNED_UNREPAIRED",
]

# Test_Cases.xlsx "Durum Geçişi" geçiş matrisi: satır = başlangıç, sütun = hedef (1 = geçerli).
MATRIX = {
    "RECEIVED": "01000001",
    "DIAGNOSING": "00100001",
    "AWAITING_APPROVAL": "00010001",
    "APPROVED": "00001001",
    "IN_REPAIR": "00000100",
    "READY": "00000010",
    "DELIVERED": "00000000",
    "RETURNED_UNREPAIRED": "00000000",
}
VALID = [(a, b) for a in ORDER for i, b in enumerate(ORDER) if MATRIX[a][i] == "1"]
INVALID = [(a, b) for a in ORDER for b in ORDER if (a, b) not in VALID]

STAFF_OK = TransitionContext(
    actor_role="ADMIN",
    customer_owns_current_quote=True,
    has_valid_quote=True,
    return_reason="Müşteri onarımdan vazgeçti",
    final_amount_kurus=100,
    paid_kurus=100,
)
CUSTOMER_OK = TransitionContext(actor_role="CUSTOMER", customer_owns_current_quote=True)


def context_for(pair):
    return CUSTOMER_OK if pair == ("AWAITING_APPROVAL", "APPROVED") else STAFF_OK


@pytest.mark.tc("TC-U-08")
@pytest.mark.req("FR-05", "BR-04")
@pytest.mark.level("unit")
def test_ten_valid_transitions_accepted_with_their_conditions():
    assert len(VALID) == 10
    for current, target in VALID:
        assert check_transition(current, target, context_for((current, target))) == Status(target)

    # koşullu geçişlerin olumsuz yüzü
    staff = TransitionContext(actor_role="TECHNICIAN", has_valid_quote=True)
    with pytest.raises(TransitionError, match="geçerli bir teklif"):
        check_transition("DIAGNOSING", "AWAITING_APPROVAL", TransitionContext("TECHNICIAN"))
    assert check_transition("DIAGNOSING", "AWAITING_APPROVAL", staff) == Status.AWAITING_APPROVAL
    for ctx in (
        TransitionContext("TECHNICIAN", customer_owns_current_quote=True),  # personel onaylayamaz
        TransitionContext("CUSTOMER", customer_owns_current_quote=False),  # başkasının/eski teklif
    ):
        with pytest.raises(TransitionError, match="müşterinin kendisi"):
            check_transition("AWAITING_APPROVAL", "APPROVED", ctx)
    for current, target in [
        ("RECEIVED", "DIAGNOSING"),
        ("APPROVED", "IN_REPAIR"),
        ("IN_REPAIR", "READY"),
    ]:
        with pytest.raises(TransitionError, match="yetkili personel"):
            check_transition(current, target, TransitionContext("CUSTOMER"))


@pytest.mark.tc("TC-U-09")
@pytest.mark.req("FR-05", "BR-04", "BR-05")
@pytest.mark.level("unit")
def test_all_64_pairs_exactly_ten_valid_and_54_invalid_rejected():
    assert len(VALID) == 10 and len(INVALID) == 54 and len(VALID) + len(INVALID) == 64
    accepted = rejected = 0
    for current in ORDER:
        for target in ORDER:
            pair = (current, target)
            if pair in VALID:
                assert check_transition(current, target, context_for(pair)) == Status(target)
                accepted += 1
            else:
                # en elverişli bağlamla bile reddedilmeli: ret nedeni çiftin kendisidir
                with pytest.raises(TransitionError):
                    check_transition(current, target, STAFF_OK)
                rejected += 1
    assert (accepted, rejected) == (10, 54)

    with pytest.raises(TransitionError, match="onayı olmadan tamir"):
        check_transition("AWAITING_APPROVAL", "IN_REPAIR", STAFF_OK)  # BR-04
    with pytest.raises(TransitionError, match="teslime hazır"):
        check_transition("IN_REPAIR", "DELIVERED", STAFF_OK)  # BR-05


@pytest.mark.tc("TC-U-10")
@pytest.mark.req("FR-05", "BR-09")
@pytest.mark.level("unit")
def test_terminal_statuses_are_locked():
    for terminal in ("DELIVERED", "RETURNED_UNREPAIRED"):
        with pytest.raises(TransitionError, match="kapalıdır"):
            assert_editable(terminal)
        for target in ORDER:
            with pytest.raises(TransitionError, match="kapalıdır"):
                check_transition(terminal, target, STAFF_OK)
    for open_status in ORDER[:6]:
        assert_editable(open_status)  # açık kayıtlarda hata yok


@pytest.mark.tc("TC-U-11")
@pytest.mark.req("FR-08", "BR-05", "BR-06", "BR-16")
@pytest.mark.level("unit")
def test_delivery_and_return_decision_table_d1_to_d8():
    staff = "TECHNICIAN"
    reason = "Müşteri onarımdan vazgeçti"
    # D1: READY, ücretsiz (nihai tutar açıkça 0 kayıtlı)
    free = TransitionContext(staff, final_amount_kurus=0)
    assert check_transition("READY", "DELIVERED", free) == Status.DELIVERED
    # D2: READY, ücretli ve tam ödenmiş
    paid = TransitionContext(staff, final_amount_kurus=180_000, paid_kurus=180_000)
    assert check_transition("READY", "DELIVERED", paid) == Status.DELIVERED
    # D3: READY, ücretli, ödeme yok / eksik
    for amount in (0, 179_999):
        unpaid = TransitionContext(staff, final_amount_kurus=180_000, paid_kurus=amount)
        with pytest.raises(TransitionError, match="Ödeme tamamlanmadan"):
            check_transition("READY", "DELIVERED", unpaid)
    # D4: READY olmayan durumdan normal teslim
    with pytest.raises(TransitionError, match="teslime hazır"):
        check_transition("IN_REPAIR", "DELIVERED", TransitionContext(staff))
    # D5: tamir öncesi durum + gerekçe → iade
    for before in ("RECEIVED", "DIAGNOSING", "AWAITING_APPROVAL", "APPROVED"):
        result = check_transition(
            before, "RETURNED_UNREPAIRED", TransitionContext(staff, return_reason=reason)
        )
        assert result == Status.RETURNED_UNREPAIRED
    # D6: gerekçe yok (boş / yalnız boşluk)
    for missing in (None, "", "   "):
        with pytest.raises(TransitionError, match="gerekçesi"):
            check_transition(
                "RECEIVED", "RETURNED_UNREPAIRED", TransitionContext(staff, return_reason=missing)
            )
    with pytest.raises(TransitionError, match="yetkili personel"):
        check_transition(
            "RECEIVED", "RETURNED_UNREPAIRED", TransitionContext("CUSTOMER", return_reason=reason)
        )
    # D7: tamir başlamışken iade
    for started in ("IN_REPAIR", "READY"):
        with pytest.raises(TransitionError, match="Tamir başladıktan sonra"):
            check_transition(
                started, "RETURNED_UNREPAIRED", TransitionContext(staff, return_reason=reason)
            )
    # D8: kapalı kayıtta değişiklik
    for closed in ("DELIVERED", "RETURNED_UNREPAIRED"):
        with pytest.raises(TransitionError, match="kapalıdır"):
            check_transition(closed, "READY", TransitionContext(staff))


@pytest.mark.tc("TC-U-11")
@pytest.mark.req("FR-08", "BR-06")
@pytest.mark.level("unit")
def test_delivery_is_rejected_when_final_amount_is_unknown_and_unpaid_is_none():
    """PR #2 bulgusu 1: bilinmeyen nihai tutar (None) 0 sayılıp ödeme kapısını atlamamalı."""
    with pytest.raises(TransitionError, match="Nihai tutar"):
        check_transition("READY", "DELIVERED", TransitionContext("TECHNICIAN"))
    with pytest.raises(TransitionError, match="Nihai tutar"):
        check_transition("READY", "DELIVERED", TransitionContext("ADMIN", paid_kurus=500))
    # ödeme bilgisi yok (None) ve tutar > 0: 0 sayılır, eksik ödeme reddedilir
    with pytest.raises(TransitionError, match="Ödeme tamamlanmadan"):
        check_transition(
            "READY", "DELIVERED", TransitionContext("TECHNICIAN", final_amount_kurus=1)
        )
    # ödeme bilgisi yok ama tutar 0: ücretsiz teslim serbest
    ctx = TransitionContext("TECHNICIAN", final_amount_kurus=0)
    assert check_transition("READY", "DELIVERED", ctx) == Status.DELIVERED


@pytest.mark.supporting("ADR-10: müşteri reddi durum makinesi kuralları (TC-U-08/09'u tamamlar)")
def test_customer_may_reject_only_own_current_quote_without_reason():
    mine = TransitionContext("CUSTOMER", customer_owns_current_quote=True)
    assert (
        check_transition("AWAITING_APPROVAL", "RETURNED_UNREPAIRED", mine)
        == Status.RETURNED_UNREPAIRED
    )  # gerekçe yok: sorun değil
    with pytest.raises(TransitionError, match="müşterinin kendisi"):
        check_transition("AWAITING_APPROVAL", "RETURNED_UNREPAIRED", TransitionContext("CUSTOMER"))
    # müşteri başka durumlardan iade başlatamaz
    for before in ("RECEIVED", "DIAGNOSING", "APPROVED"):
        with pytest.raises(TransitionError, match="yetkili personel"):
            check_transition(before, "RETURNED_UNREPAIRED", mine)
    # personel yolu değişmedi: gerekçe zorunlu
    with pytest.raises(TransitionError, match="gerekçesi"):
        check_transition(
            "AWAITING_APPROVAL", "RETURNED_UNREPAIRED", TransitionContext("TECHNICIAN")
        )
