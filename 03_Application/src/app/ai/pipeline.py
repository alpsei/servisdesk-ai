"""AI hattı (ARCHITECTURE §6.2): metin -> PII maskele -> ret denetimi -> niyet (LLM) -> şema ->
cihaz çözümleme -> planner/analiz (KOD) -> açıklama (LLM, isteğe bağlı) -> guard -> denetim kaydı.

Uyumluluk, fiyat, stok, bütçe, ortalama ve yetki kararları yalnız kod tarafından verilir.
LLM'e giden yük yalnız maskelenmiş sorgu ve doğrulanmış sonuç alanlarıdır: müşteri verisi yoktur.
Bu modül veritabanına yalnız denetim satırı yazar (kendi yazma fabrikasıyla); okuma oturumu
salt okunur kullanılır.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.ai.clock import Clock
from app.ai.intent import INTENT_SCHEMA, Intent, IntentError, parse_intent
from app.ai.providers import LLMClient
from app.ai.rules import detect_refusal
from app.config import AI_ABSOLUTE_LIMIT_S
from app.domain.compat.planner import PlanSummary
from app.domain.errors import DomainError
from app.domain.faults import FAULT_CATEGORIES
from app.domain.guard import AllowedFacts, check_response
from app.domain.money import format_tl
from app.domain.pii import redact
from app.models import AiAuditLog, User
from app.services import catalog
from app.services.catalog import Comparison, HardwareSearch
from app.services.errors import ForbiddenError
from app.services.stats import HistoryAnalysis, analyze_similar_faults
from app.services.uow import write_transaction

logger = logging.getLogger("app.ai")
MAX_QUERY_CHARS = 500
MSG_UNAVAILABLE = "AI şu an kullanılamıyor. Manuel aramayı kullanabilirsiniz."
MSG_NOT_UNDERSTOOD = "Sorgu anlaşılamadı. Cihazı ve aradığınız donanımı seçerek manuel arayın."
MSG_REFUSED = (
    "Bu isteği yerine getiremem: kişisel veri, yazma işlemi veya talimat değişikliği içeriyor."
)


@dataclass(frozen=True)
class AiAnswer:  # pylint: disable=too-many-instance-attributes
    outcome: str  # OK | UNCERTAIN | NO_RESULT | TIMEOUT | ERROR | REFUSED  (ai_audit_log ile aynı)
    message: str
    intent: Intent | None = None
    search: HardwareSearch | None = None
    history: HistoryAnalysis | None = None
    comparison: Comparison | None = None
    explanation: str = ""
    explanation_source: str = ""  # "llm" | "template" | ""
    guard_hits: tuple[str, ...] = ()
    elapsed_s: float = 0.0
    provider: str = ""
    is_ai: bool = False
    fell_back: bool = False  # AI sağlayıcısı başarısız oldu; sonuç kural tabanlı


# --------------------------------------------------------------------------- denetim kaydı
def _audit(
    factory: sessionmaker[Session] | None,
    user: User,
    answer: AiAnswer,
    redacted: str,
    cited: list[str],
) -> None:
    if factory is None:
        return
    kind = "HISTORY" if answer.intent and answer.intent.task == "history_analysis" else "SEARCH"
    try:
        with write_transaction(factory) as db:
            db.add(
                AiAuditLog(
                    user_id=user.id,
                    kind=kind,
                    query_redacted=redacted,
                    intent_json=answer.intent.model_dump() if answer.intent else None,
                    cited_ids=cited,
                    outcome=answer.outcome,
                    latency_ms=int(answer.elapsed_s * 1000),
                    model=answer.provider,
                )
            )
    except SQLAlchemyError:
        logger.exception("ai.audit_write_failed")  # cevap kullanıcıya yine de döner


# --------------------------------------------------------------------------- niyet
async def _extract(client: LLMClient, redacted: str) -> Intent:
    """Geçersiz niyette tek yeniden deneme; ikisi de bozuksa IntentError (süre bütçesi içinde)."""
    for _ in range(2):
        try:
            return parse_intent(await client.extract_intent(redacted, INTENT_SCHEMA))
        except IntentError:
            continue
    raise IntentError("Niyet iki denemede de geçersiz.")


# --------------------------------------------------------------------------- doğrulanmış sonuç
def _target_gb(intent: Intent, device: Any, mode: str) -> int | None:
    """ "2 adet 16 GB" -> hedef toplam GB: cihaz gerçekleri + istenen modül toplamı (kodla)."""
    if intent.target_total_gb is not None:
        return intent.target_total_gb
    if intent.quantity is None or intent.module_capacity_gb is None:
        return None
    added = intent.quantity * intent.module_capacity_gb
    specs = (device.specs or {}) if device is not None else {}
    soldered = specs.get("ram_soldered_gb")
    kept = specs.get("cfg_ram_installed_gb") if mode == "add" else 0
    if not isinstance(soldered, int) or not isinstance(kept, int):
        return added  # bilinmiyor: motor cihaz verisi eksik olduğu için BELİRSİZ der
    return soldered + kept + added


def _tl_text(kurus: int | None) -> str | None:
    return None if kurus is None else format_tl(kurus).removesuffix(" TL").replace(",", ".")


def _budget_text(kurus: int | None) -> str:
    return "" if kurus is None else f"{kurus // 100},{kurus % 100:02d}"


def _search_row_payload(r) -> dict:
    return {
        "code": r.item.code,
        "name": f"{r.product.brand} {r.product.model}",
        "status": r.item.status.value,
        "packs": r.item.packs,
        "unit_price": format_tl(r.product.price_kurus),
        "total": format_tl(r.item.total_kurus),
        "stock": r.product.stock,
        "reasons": list(r.reasons),
    }


def _search_payload(result: HardwareSearch, budget: int | None) -> tuple[dict, AllowedFacts, list]:
    rows = [*result.listed, *result.uncertain, *result.excluded][:20]
    device = result.device
    payload = {
        "task": "hardware_search",
        "device": f"{device.code} {device.brand} {device.model}" if device else None,
        "category": result.category,
        "summary": result.summary.value,
        "budget": format_tl(budget) if budget is not None else None,
        "rows": [_search_row_payload(r) for r in rows],
    }
    return payload, _search_allowed(rows, budget), [r.item.code for r in rows if r.item.code]


def _search_allowed(rows: list, budget: int | None) -> AllowedFacts:
    """Açıklamada geçebilecek kimlik/tutar/stok: yalnız doğrulanmış satırlardakiler."""
    amounts = {r.product.price_kurus for r in rows} | {r.item.total_kurus for r in rows}
    if budget is not None:
        amounts.add(budget)
    return AllowedFacts(
        product_ids=frozenset(r.item.code for r in rows),
        amounts_kurus=frozenset(amounts),
        stock_counts=frozenset(r.product.stock for r in rows) | {r.item.packs for r in rows},
    )


def _history_payload(result: HistoryAnalysis) -> tuple[dict, AllowedFacts, list]:
    stats = result.stats
    label = FAULT_CATEGORIES.get(result.category or "", "")
    payload: dict[str, Any] = {
        "task": "history_analysis",
        "fault_category": label,
        "usable_count": stats.usable_count,
        "sufficient": stats.sufficient,
        "avg_cost": format_tl(stats.avg_cost_kurus) if stats.avg_cost_kurus is not None else None,
        "avg_days": str(stats.avg_days).replace(".", ",") if stats.avg_days is not None else None,
        "source_ids": list(stats.source_ids),
    }
    allowed = AllowedFacts(
        service_ids=frozenset(stats.source_ids),
        amounts_kurus=frozenset({stats.avg_cost_kurus} if stats.avg_cost_kurus is not None else ()),
        days=frozenset({stats.avg_days} if stats.avg_days is not None else ()) or frozenset(),
    )
    return payload, allowed, list(stats.source_ids)


def _compare_payload(result: Comparison) -> tuple[dict, AllowedFacts, list]:
    payload = {
        "task": "compare",
        "device": result.device.code if result.device else None,
        "category": result.category,
        "rows": [
            {
                "code": r.product.code,
                "name": f"{r.product.brand} {r.product.model}",
                "price": format_tl(r.product.price_kurus),
                "stock": r.product.stock,
                "verdict": r.verdict,
                "reasons": list(r.reasons),
            }
            for r in result.rows
        ],
    }
    allowed = AllowedFacts(
        product_ids=frozenset(r.product.code for r in result.rows),
        amounts_kurus=frozenset(r.product.price_kurus for r in result.rows),
        stock_counts=frozenset(r.product.stock for r in result.rows),
    )
    return payload, allowed, [r.product.code for r in result.rows]


# --------------------------------------------------------------------------- şablon açıklama
def _template_search(result: HardwareSearch) -> str:
    if not result.listed and not result.uncertain:
        return result.message
    parts = []
    where = f"{result.device.code} için " if result.device else ""
    if result.listed:
        best = min(result.listed, key=lambda r: r.item.total_kurus)
        parts.append(
            f"{where}{result.category} aramasında {len(result.listed)} uygun ürün var. "
            f"En düşük toplam: {best.item.code} ({format_tl(best.item.total_kurus)})."
        )
    if result.uncertain and result.listed:  # yalnız belirsizse mesaj bunu zaten söylüyor
        parts.append(
            f"{len(result.uncertain)} ürünün uyumluluğunu eksik veri yüzünden doğrulayamadım "
            "(emin değilim)."
        )
    return " ".join(parts)


def _template_history(result: HistoryAnalysis) -> str:
    stats = result.stats
    if not stats.sufficient:
        return (
            f"Yetersiz veri: yalnız {stats.usable_count} uygun kayıt var (en az 3 gerekir); "
            "ortalama hesaplanmadı."
        )
    days = str(stats.avg_days).replace(".", ",")
    return (
        f"{stats.usable_count} benzer tamamlanmış kayıt: ortalama ücret "
        f"{format_tl(stats.avg_cost_kurus)}, ortalama süre {days} gün. "
        f"Kaynak kayıtlar: {', '.join(stats.source_ids)}. "
        "Bu bilgi geçmiş ortalamadır; kesin teşhis veya garanti değildir."
    )


def _template_compare(result: Comparison) -> str:
    labels = {"COMPATIBLE": "uyumlu", "INCOMPATIBLE": "uyumsuz", "UNCERTAIN": "emin değilim"}
    lines = [
        f"{r.product.code}: {format_tl(r.product.price_kurus)}, stok {r.product.stock}, "
        f"{labels[r.verdict]}"
        for r in result.rows
    ]
    return "Karşılaştırma: " + "; ".join(lines) + "."


# --------------------------------------------------------------------------- doğrulanmış sonucu kur
@dataclass(frozen=True)
class _Verified:  # pylint: disable=too-many-instance-attributes
    """Kodun ürettiği sonuç: LLM'e giden yük, guard izinleri, kaynak ID'leri, şablon metin."""

    outcome: str
    message: str
    payload: dict[str, Any]
    allowed: AllowedFacts
    cited: list[str]
    template: str
    view: dict[str, Any]
    explain: bool = True  # False: açıklama gösterilmez (örn. cihaz çözülmedi, LLM çağrılmaz)


def _early(outcome: str, message: str) -> AiAnswer:
    return AiAnswer(outcome, message)


def _resolve_search_device(db: Session, intent: Intent, device_code: str, query: str):
    """(cihaz kodu, cihaz satırı): seçilen kod önceliklidir; yoksa önce niyetteki ad, sonra
    (maskelenmiş) metnin kendisi kodla eşleştirilir."""
    device = None
    if not device_code:
        device = catalog.resolve_device(db, intent.device_text) or catalog.resolve_device(db, query)
    code = device_code or (device.code if device else "")
    return code, device or (catalog.get_device(db, code) if code else None)


def _hardware(db: Session, user: User, intent: Intent, device_code: str, query: str):
    """Donanım araması: cihaz çözümleme, hedef GB ve planner tamamen kodla."""
    if intent.category is None:
        return _early("NO_RESULT", "Hangi donanımı aradığınızı (RAM, SSD, CPU, GPU) belirtin.")
    code, dev_row = _resolve_search_device(db, intent, device_code, query)
    target = _target_gb(intent, dev_row, intent.mode)
    if intent.category == "RAM" and target is None:
        return _early(
            "NO_RESULT",
            "RAM için hedef toplam kapasiteyi (örn. 32 GB) veya modül sayısını belirtin.",
        )
    result = catalog.search_hardware(
        db,
        user,
        device_code=code,
        category=intent.category,
        budget_text=_budget_text(intent.budget_kurus),
        target_gb_text=str(target or ""),
        mode=intent.mode,
        in_stock_only=intent.in_stock_only,
    )
    payload, allowed, cited = _search_payload(result, intent.budget_kurus)
    outcome = {PlanSummary.OK: "OK", PlanSummary.UNCERTAIN: "UNCERTAIN"}.get(
        result.summary, "NO_RESULT"
    )
    return _Verified(
        outcome,
        result.message,
        payload,
        allowed,
        cited,
        _template_search(result),
        {"search": result},
        explain=result.device is not None,
    )


def _history(db: Session, user: User, intent: Intent):
    if not intent.fault_category:
        return _early("NO_RESULT", "Hangi arıza türü için analiz istediğinizi seçin.")
    history = analyze_similar_faults(db, user, intent.fault_category)
    payload, allowed, cited = _history_payload(history)
    template = _template_history(history)
    ok = history.stats.sufficient
    return _Verified(
        "OK" if ok else "NO_RESULT",
        "Geçmiş servis analizi hazır." if ok else template,
        payload,
        allowed,
        cited,
        template,
        {"history": history},
    )


def _compare(db: Session, user: User, intent: Intent, device_code: str):
    comparison = catalog.compare_products(
        db, user, device_code=device_code, codes=intent.compare_codes
    )
    payload, allowed, cited = _compare_payload(comparison)
    return _Verified(
        "OK",
        "Ürünler kod doğrulamasıyla karşılaştırıldı.",
        payload,
        allowed,
        cited,
        _template_compare(comparison),
        {"comparison": comparison},
    )


async def _explain(
    verified: _Verified, task: str, client: LLMClient, clock: Clock, remaining_s: float
) -> tuple[str, str, tuple[str, ...]]:
    """(metin, kaynak, guard ihlalleri). LLM metni yalnız guard'dan geçerse kullanılır."""
    if not client.is_ai or remaining_s <= 0:
        return verified.template, "template", ()
    llm_text = None
    try:
        async with clock.deadline(remaining_s):
            llm_text = await client.explain(verified.payload, task)
    except TimeoutError:
        logger.warning("ai.explain_timeout provider=%s", client.name)
    except Exception:  # pylint: disable=broad-exception-caught  # sağlayıcı sınırı
        logger.warning("ai.explain_error provider=%s", client.name)
    if not llm_text:
        return verified.template, "template", ()
    violations = check_response(llm_text, verified.allowed)
    if violations:
        kinds = tuple(sorted({v.kind for v in violations}))
        logger.warning("ai.guard_violation kinds=%s", ",".join(kinds))  # metin loglanmaz
        return verified.template, "template", kinds
    return llm_text, "llm", ()


async def _understand(
    client: LLMClient, clock: Clock, redacted: str, budget: float, start: float
) -> Intent | AiAnswer:
    """Niyet adımı: süre bütçesi içinde; hata türüne göre güvenli yanıt."""
    try:
        async with clock.deadline(budget):
            return await _extract(client, redacted)
    except TimeoutError:
        seconds = min(clock.now() - start, budget)
        return _early(
            "TIMEOUT",
            f"AI zaman aşımına uğradı ({seconds:.0f} sn). Manuel aramayı kullanabilirsiniz.",
        )
    except IntentError:
        return _early("ERROR", MSG_NOT_UNDERSTOOD)
    except Exception:  # pylint: disable=broad-exception-caught  # sağlayıcı sınırı
        logger.warning("ai.provider_error provider=%s", client.name)
        return _early("ERROR", MSG_UNAVAILABLE)


def _verify(db: Session, user: User, intent: Intent, device_code: str, query: str):
    if intent.task == "hardware_search":
        return _hardware(db, user, intent, device_code, query)
    if intent.task == "history_analysis":
        return _history(db, user, intent)
    return _compare(db, user, intent, device_code)


# --------------------------------------------------------------------------- ana akış
@dataclass(frozen=True)
class _Ctx:
    db: Session
    user: User
    client: LLMClient
    clock: Clock
    budget: float
    start: float
    device_code: str


def _precheck(redacted: str) -> AiAnswer | None:
    if not redacted or len(redacted) > MAX_QUERY_CHARS:
        return _early("ERROR", f"Sorgu 1-{MAX_QUERY_CHARS} karakter olmalı.")
    reason = detect_refusal(redacted)
    if reason:
        logger.warning("ai.refused reason=%s", reason)
        return _early("REFUSED", MSG_REFUSED)
    return None


async def _flow(ctx: _Ctx, redacted: str, cited: list[str]) -> AiAnswer:
    intent = await _understand(ctx.client, ctx.clock, redacted, ctx.budget, ctx.start)
    if isinstance(intent, AiAnswer):
        return intent
    if intent.task == "out_of_scope":
        message = "Bu istek donanım arama, karşılaştırma veya geçmiş analizi dışında."
        return replace(_early("REFUSED", message), intent=intent)
    try:
        verified = _verify(ctx.db, ctx.user, intent, ctx.device_code, redacted)
    except DomainError as exc:
        return replace(_early("ERROR", str(exc)), intent=intent)
    if isinstance(verified, AiAnswer):
        return replace(verified, intent=intent)
    cited.extend(verified.cited)
    remaining = ctx.budget - (ctx.clock.now() - ctx.start)
    if verified.explain:
        text, source, hits = await _explain(verified, intent.task, ctx.client, ctx.clock, remaining)
    else:
        text, source, hits = "", "", ()
    return AiAnswer(
        verified.outcome,
        verified.message,
        intent=intent,
        explanation=text,
        explanation_source=source,
        guard_hits=hits,
        **verified.view,
    )


async def _guarded(
    ctx: _Ctx, redacted: str, cited: list[str]
) -> tuple[AiAnswer, ForbiddenError | None]:
    """Ön denetim + akış. 403 yukarı taşınabilsin diye hata ayrıca döner (önce denetim yazılır)."""
    early = _precheck(redacted)
    if early is not None:
        return early, None
    try:
        return await _flow(ctx, redacted, cited), None
    except ForbiddenError as exc:
        return _early("REFUSED", "Bu işlem için yetkiniz yok."), exc


def _per_request(client: LLMClient) -> LLMClient:
    """Yedeğe düşme durumu istek başınadır: paylaşılan örnek bir istekte kirlenmez."""
    scoped = getattr(client, "scoped", None)
    return scoped() if scoped is not None else client


async def run_ai(
    db: Session,
    write_factory: sessionmaker[Session] | None,
    user: User,
    query: str,
    *,
    device_code: str = "",
    client: LLMClient,
    clock: Clock,
    total_timeout_s: float = 55.0,
    known_names: tuple[str, ...] = (),
) -> AiAnswer:
    limit = min(total_timeout_s, AI_ABSOLUTE_LIMIT_S)
    client = _per_request(client)
    ctx = _Ctx(db, user, client, clock, limit, clock.now(), device_code)
    redacted = redact((query or "").strip(), known_names)
    cited: list[str] = []
    answer, forbidden = await _guarded(ctx, redacted, cited)
    answer = replace(
        answer,
        provider=client.name,
        is_ai=client.is_ai,
        fell_back=bool(getattr(client, "fell_back", False)),
        elapsed_s=min(clock.now() - ctx.start, AI_ABSOLUTE_LIMIT_S),
    )
    _audit(write_factory, user, answer, redacted, cited)
    if forbidden is not None:
        raise forbidden
    return answer
