"""Servis durum makinesi: 8 durum, 10 geçerli geçiş (BR-04, BR-05, BR-06, BR-09, BR-16)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.domain.errors import TransitionError


class Status(StrEnum):
    RECEIVED = "RECEIVED"
    DIAGNOSING = "DIAGNOSING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    IN_REPAIR = "IN_REPAIR"
    READY = "READY"
    DELIVERED = "DELIVERED"
    RETURNED_UNREPAIRED = "RETURNED_UNREPAIRED"


S = Status
STAFF_ROLES = frozenset({"ADMIN", "TECHNICIAN"})
TERMINAL = frozenset({S.DELIVERED, S.RETURNED_UNREPAIRED})
PRE_REPAIR = (S.RECEIVED, S.DIAGNOSING, S.AWAITING_APPROVAL, S.APPROVED)  # onarım başlamadı

_LINEAR = (
    (S.RECEIVED, S.DIAGNOSING),
    (S.DIAGNOSING, S.AWAITING_APPROVAL),
    (S.AWAITING_APPROVAL, S.APPROVED),
    (S.APPROVED, S.IN_REPAIR),
    (S.IN_REPAIR, S.READY),
    (S.READY, S.DELIVERED),
)
VALID_TRANSITIONS = frozenset(_LINEAR) | {(s, S.RETURNED_UNREPAIRED) for s in PRE_REPAIR}


@dataclass(frozen=True)
class TransitionContext:
    """Geçiş kararı için gereken olgular. Nasıl bulunduklarını üst katman belirler."""

    actor_role: str  # ADMIN | TECHNICIAN | CUSTOMER
    customer_owns_current_quote: bool = False  # müşteri kendi servisinin GÜNCEL teklifini onaylıyor
    has_valid_quote: bool = False  # kayıtlı, geçerli teklif var
    return_reason: str | None = None  # kayıtlı ret/iade kararı gerekçesi
    final_amount_kurus: int | None = None  # None = bilinmiyor (0 değil: ücretsiz ile karışmaz)
    paid_kurus: int | None = None  # None = ödeme bilgisi yok (0 sayılır)


QUOTE_STATUSES = frozenset({S.DIAGNOSING})  # teklif yalnız arıza incelenirken (ADR-10/3)
PART_STATUSES = frozenset({S.APPROVED, S.IN_REPAIR})  # parça kullanımı (ADR-10/4)


def assert_quote_allowed(status: Status | str) -> None:
    if Status(status) not in QUOTE_STATUSES:
        raise TransitionError("Teklif yalnız arıza incelenirken kaydedilebilir.")


def assert_parts_allowed(status: Status | str) -> None:
    if Status(status) not in PART_STATUSES:
        raise TransitionError("Parça yalnız tamir onaylandı veya tamirde durumunda kullanılabilir.")


def allowed_targets(current: Status | str) -> frozenset[Status]:
    current = Status(current)
    return frozenset(t for (c, t) in VALID_TRANSITIONS if c == current)


def assert_editable(status: Status | str) -> None:
    """Terminal durumdaki kayıtta hiçbir değişikliğe izin verilmez (BR-09)."""
    if Status(status) in TERMINAL:
        raise TransitionError("Bu kayıt kapalıdır, değiştirilemez (BR-09).")


def _invalid_pair_message(current: Status, target: Status) -> str:
    if target == S.IN_REPAIR:
        return "Müşteri onayı olmadan tamir başlatılamaz (BR-04)."
    if target == S.DELIVERED:
        return "Yalnız teslime hazır kayıt teslim edilebilir (BR-05)."
    if target == S.RETURNED_UNREPAIRED:
        return "Tamir başladıktan sonra tamirsiz iade yapılamaz (BR-05)."
    return f"{current} durumundan {target} durumuna geçiş tanımlı değil."


def _check_return(pair: tuple[Status, Status], is_staff: bool, ctx: TransitionContext) -> None:
    """Tamirsiz iade: personel gerekçeyle (BR-05); müşteri yalnız kendi güncel teklifini reddederek
    ve gerekçesiz (ADR-10)."""
    if ctx.actor_role == "CUSTOMER" and pair == (S.AWAITING_APPROVAL, S.RETURNED_UNREPAIRED):
        if not ctx.customer_owns_current_quote:
            raise TransitionError(
                "Teklifi yalnız müşterinin kendisi, güncel teklifi için reddedebilir."
            )
        return
    if not is_staff:
        raise TransitionError("Tamirsiz iade için yetkili personel gerekir.")
    if not (ctx.return_reason and ctx.return_reason.strip()):
        raise TransitionError("Tamirsiz iade için kayıtlı ret/iade gerekçesi gerekir.")


def check_transition(current: Status | str, target: Status | str, ctx: TransitionContext) -> Status:
    """Geçişe izin veriliyorsa hedef durumu döner; değilse TransitionError fırlatır."""
    current, target = Status(current), Status(target)
    assert_editable(current)
    if (current, target) not in VALID_TRANSITIONS:
        raise TransitionError(_invalid_pair_message(current, target))

    is_staff = ctx.actor_role in STAFF_ROLES
    pair = (current, target)

    if target == S.RETURNED_UNREPAIRED:
        _check_return(pair, is_staff, ctx)
    elif pair == (S.AWAITING_APPROVAL, S.APPROVED):
        _check_customer_approval(ctx)
    else:
        _check_staff_transition(pair, is_staff, ctx)
    return target


def _check_customer_approval(ctx: TransitionContext) -> None:
    if ctx.actor_role != "CUSTOMER" or not ctx.customer_owns_current_quote:
        raise TransitionError(
            "Teklifi yalnız müşterinin kendisi, güncel teklifi için onaylayabilir."
        )


def _check_staff_transition(
    pair: tuple[Status, Status], is_staff: bool, ctx: TransitionContext
) -> None:
    if not is_staff:
        raise TransitionError("Bu işlem için yetkili personel gerekir.")
    if pair == (S.DIAGNOSING, S.AWAITING_APPROVAL) and not ctx.has_valid_quote:
        raise TransitionError("Müşteri onayına göndermek için geçerli bir teklif kaydedilmeli.")
    if pair == (S.READY, S.DELIVERED):
        if ctx.final_amount_kurus is None:
            raise TransitionError("Nihai tutar kayıtlı değil; teslim edilemez (BR-06).")
        if (ctx.paid_kurus or 0) < ctx.final_amount_kurus:
            raise TransitionError("Ödeme tamamlanmadan teslim edilemez (BR-06).")
