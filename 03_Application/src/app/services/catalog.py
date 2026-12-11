"""Katalog: ürün/cihaz arama, yönetici fiyat-stok güncelleme (denetimli) ve donanım arama.

Donanım arama kural tabanlıdır (`rules` sağlayıcısı): uyumluluk kararı yalnız
`domain.compat.planner.plan` tarafından verilir; LLM yoktur.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.compat.engine import check_compatibility
from app.domain.compat.filters import ListingStatus
from app.domain.compat.planner import CatalogProduct, PlanItem, PlanResult, PlanSummary, plan
from app.domain.errors import ValidationError
from app.domain.money import format_tl, tl_to_kurus
from app.domain.text import fold_tr
from app.models import (
    CATEGORIES,
    DEVICE_TYPES,
    ROLES,
    CatalogAudit,
    CatalogEvent,
    DeviceCpuSupport,
    DeviceModel,
    Product,
    User,
)
from app.services.errors import ForbiddenError, NotFoundError
from app.services.permissions import require_admin
from app.services.uow import write_transaction

SEARCH_CATEGORIES = tuple(c for c in CATEGORIES if c != "OTHER")
MODES = ("add", "replace")
MAX_STOCK = 1_000_000  # makul üst sınır; yazım hatasını (fazladan sıfır) erken yakalar
MAX_TL = 10_000_000

STATUS_LABELS = {
    ListingStatus.LISTED: "Uygun",
    ListingStatus.INCOMPATIBLE: "Uyumsuz",
    ListingStatus.UNCERTAIN: "Emin değilim",
    ListingStatus.EXCLUDED_BUDGET: "Bütçeyi aşıyor",
    ListingStatus.EXCLUDED_STOCK: "Stok yetersiz",
    ListingStatus.NO_COMBINATION: "Hedef kapasiteye ulaşmıyor",
}


# ------------------------------------------------------------------ liste ve arama
def require_signed_in(actor: User) -> None:
    """Katalog okuma her role açıktır (§8) ama tanımsız rol/oturumsuz kullanıcı okuyamaz."""
    if actor is None or actor.role not in ROLES:
        raise ForbiddenError("Bu sayfa için giriş yapmalısınız.")


def _fold(text: str) -> str:
    """Arama için büyük-küçük harf ve noktalı/noktasız ı farkını eler (KINGSTON = Kingston)."""
    return fold_tr(text)


def _matches(query: str, *values: str | None) -> bool:
    needle = _fold(query.strip())
    return not needle or any(needle in _fold(v or "") for v in values)


def list_products(
    db: Session, actor: User, query: str = "", category: str = "", in_stock_only: bool = False
) -> list[Product]:
    """Etkin ürünler; kod/marka/model/parça no ile (Türkçe büyük-küçük harf duyarsız) arar."""
    require_signed_in(actor)
    if category and category not in CATEGORIES:
        raise ValidationError("Kategori listedeki değerlerden biri olmalı.")
    stmt = select(Product).where(Product.is_active.is_(True)).order_by(Product.code)
    if category:
        stmt = stmt.where(Product.category == category)
    if in_stock_only:
        stmt = stmt.where(Product.stock > 0)
    return [p for p in db.scalars(stmt) if _matches(query, p.code, p.brand, p.model, p.part_number)]


def list_devices(db: Session, actor: User, query: str = "") -> list[DeviceModel]:
    require_signed_in(actor)
    stmt = select(DeviceModel).where(DeviceModel.is_active.is_(True)).order_by(DeviceModel.code)
    return [d for d in db.scalars(stmt) if _matches(query, d.code, d.brand, d.model, d.model_code)]


def get_product(db: Session, code: str) -> Product:
    product = db.scalars(select(Product).where(Product.code == code)).first()
    if product is None:
        raise NotFoundError("Ürün bulunamadı.")
    return product


def recent_audit(
    db: Session, actor: User, product_id: int | None = None, limit: int = 10
) -> list[CatalogAudit]:
    require_admin(actor)
    stmt = select(CatalogAudit).order_by(CatalogAudit.id.desc()).limit(limit)
    if product_id is not None:
        stmt = stmt.where(CatalogAudit.product_id == product_id)
    return list(db.scalars(stmt))


# ------------------------------------------------------------------ yönetici güncellemesi
def parse_price(text: str) -> int:
    """TL metnini kuruşa çevirir (float yok; negatif ve 2'den fazla ondalık reddedilir)."""
    kurus = tl_to_kurus((text or "").strip())
    if kurus > MAX_TL * 100:
        raise ValidationError("Fiyat makul sınırın üstünde; lütfen kontrol edin.")
    return kurus


def parse_stock(text: str) -> int:
    value = (text or "").strip()
    if not value.isascii() or not value.isdigit():
        raise ValidationError("Stok negatif olmayan bir tamsayı olmalı.")
    stock = int(value)
    if stock > MAX_STOCK:
        raise ValidationError("Stok makul sınırın üstünde; lütfen kontrol edin.")
    return stock


def update_product(
    factory: sessionmaker[Session], actor: User, code: str, price_text: str, stock_text: str
) -> list[CatalogAudit]:
    """Yalnız yönetici. Fiyat ve stok tek transaction'da değişir; her değişiklik denetlenir.

    Boş bırakılan alan değiştirilmez. Değer aynıysa denetim satırı yazılmaz.
    """
    require_admin(actor)
    new_price = parse_price(price_text) if (price_text or "").strip() else None
    new_stock = parse_stock(stock_text) if (stock_text or "").strip() else None
    if new_price is None and new_stock is None:
        raise ValidationError("Fiyat veya stoktan en az biri girilmeli.")
    with write_transaction(factory) as db:
        product = get_product(db, code)
        entries = []
        for field, new in (("price_kurus", new_price), ("stock", new_stock)):
            old = getattr(product, field)
            if new is None or new == old:
                continue
            setattr(product, field, new)
            entry = CatalogAudit(
                product_id=product.id, user_id=actor.id, field=field, old_value=old, new_value=new
            )
            db.add(entry)
            entries.append(entry)
        db.flush()
        return entries


def describe_audit(entry: CatalogAudit) -> str:
    if entry.field == "price_kurus":
        return f"fiyat {format_tl(entry.old_value)} → {format_tl(entry.new_value)}"
    return f"stok {entry.old_value} → {entry.new_value}"


# ------------------------------------------------------------------ donanım arama (kurallar)
@dataclass(frozen=True)
class SearchRow:
    item: PlanItem
    product: Product
    label: str
    reasons: tuple[str, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class HardwareSearch:
    summary: PlanSummary
    message: str
    device: DeviceModel | None
    category: str
    listed: tuple[SearchRow, ...]
    uncertain: tuple[SearchRow, ...]
    excluded: tuple[SearchRow, ...]


def device_specs(device: DeviceModel) -> dict[str, Any]:
    """Motorun okuduğu düz cihaz sözlüğü (specs + device_type)."""
    return {**(device.specs or {}), "device_type": device.device_type}


def _parse_target_gb(text: str) -> int | None:
    value = (text or "").strip()
    if not value:
        return None
    if not value.isascii() or not value.isdigit() or not 1 <= int(value) <= 4096:
        raise ValidationError("Hedef GB 1-4096 arasında bir tamsayı olmalı.")
    return int(value)


def _exclusion_reason(item: PlanItem, product: Product, budget: int | None) -> tuple[str, ...]:
    if item.status is ListingStatus.EXCLUDED_BUDGET and budget is not None:
        return (
            f"Toplam {format_tl(item.total_kurus)}, bütçe {format_tl(budget)} sınırını aşıyor.",
        )
    if item.status is ListingStatus.EXCLUDED_STOCK:
        return (f"{item.packs} adet gerekiyor, stokta {product.stock} adet var.",)
    if item.status is ListingStatus.NO_COMBINATION:
        return ("Bu ürünle hedef kapasiteye tam olarak ulaşılamıyor (ürünler karıştırılmaz).",)
    return ()


def search_hardware(
    db: Session,
    actor: User,
    *,
    device_code: str,
    category: str,
    budget_text: str = "",
    target_gb_text: str = "",
    mode: str = "add",
    in_stock_only: bool = False,
) -> HardwareSearch:
    """Cihaz + kategori + bütçe + GB ile uyumlu ürünleri listeler (LLM yok)."""
    target_gb, budget = _validate_search(category, mode, target_gb_text, budget_text)
    device = get_device(db, device_code)
    products = {p.code: p for p in list_products(db, actor, category=category)}
    catalog, support = _engine_inputs(db, device, products)
    result = plan(
        category,
        device_specs(device) if device else None,
        catalog,
        target_gb=target_gb,
        mode=mode,
        budget_kurus=budget,
        in_stock_only=in_stock_only,
        support=support,
    )
    return _group_rows(result, products, budget, device, category)


def _search_row(item: PlanItem, product: Product, budget: int | None) -> SearchRow:
    compat_reasons = item.compat.reasons if item.compat else ()
    compat_notes = item.compat.notes if item.compat else ()
    reasons = (*compat_reasons, *_exclusion_reason(item, product, budget))
    return SearchRow(item, product, STATUS_LABELS[item.status], reasons, compat_notes)


def _group_rows(
    result: PlanResult,
    products: dict[str, Product],
    budget: int | None,
    device: DeviceModel | None,
    category: str,
) -> HardwareSearch:
    rows = [_search_row(item, products[item.code], budget) for item in result.items]
    over_budget = any(r.item.status is ListingStatus.EXCLUDED_BUDGET for r in rows)
    return HardwareSearch(
        result.summary,
        _summary_message(result.summary, device, budget if over_budget else None),
        device,
        category,
        tuple(r for r in rows if r.item.status is ListingStatus.LISTED),
        tuple(r for r in rows if r.item.status is ListingStatus.UNCERTAIN),
        tuple(
            r for r in rows if r.item.status not in (ListingStatus.LISTED, ListingStatus.UNCERTAIN)
        ),
    )


def _validate_search(
    category: str, mode: str, target_gb_text: str, budget_text: str
) -> tuple[int | None, int | None]:
    """(hedef GB, bütçe kuruş). Geçersiz girdi DomainError ile reddedilir."""
    if category not in SEARCH_CATEGORIES:
        raise ValidationError("Kategori RAM, SSD, CPU veya GPU olmalı.")
    if mode not in MODES:
        raise ValidationError("Kip 'ekle' veya 'değiştir' olmalı.")
    target_gb = _parse_target_gb(target_gb_text)
    if category == "RAM" and target_gb is None:
        raise ValidationError("RAM araması için hedef GB gerekir.")
    budget = parse_price(budget_text) if (budget_text or "").strip() else None
    return target_gb, budget


def _engine_inputs(db: Session, device: DeviceModel | None, products: dict[str, Product]):
    """Motorun okuduğu katalog satırları ve (cihaz için) CPU destek listesi."""
    catalog = [
        CatalogProduct(p.id, p.code, p.category, p.price_kurus, p.stock, p.specs or {})
        for p in products.values()
    ]
    support: dict[int, str | None] = {}
    if device is not None:
        support = {
            row.product_id: row.min_bios_version
            for row in db.scalars(
                select(DeviceCpuSupport).where(DeviceCpuSupport.device_id == device.id)
            )
        }
    return catalog, support


def _summary_message(
    summary: PlanSummary, device: DeviceModel | None, over_budget: int | None = None
) -> str:
    if device is None:
        return "Cihaz modeli bulunamadı; listeden bir cihaz modeli seçin."
    if over_budget is not None and summary is PlanSummary.NO_SUITABLE_PRODUCT:
        return (
            f"Bütçenize ({format_tl(over_budget)}) uyan uyumlu ürün yok; "
            "bütçeyi aşan ürünler aşağıda."
        )
    if over_budget is not None and summary is PlanSummary.UNCERTAIN:
        return (
            f"Bütçenize ({format_tl(over_budget)}) uyan doğrulanmış uyumlu ürün yok; bütçeyi "
            "aşan ürünler ve uyumluluğu doğrulayamadığım (emin olmadığım) ürünler aşağıda."
        )
    return {
        PlanSummary.OK: "Cihazınızla uyumlu ürünler listelendi.",
        PlanSummary.UNCERTAIN: (
            "Cihaz veya ürün verisi eksik olduğu için uyumluluğu doğrulayamıyorum; "
            "emin olmadığım ürünler ayrıca gösterildi."
        ),
        PlanSummary.NO_SUITABLE_PRODUCT: "Uygun ürün bulunamadı; elenme nedenleri aşağıda.",
        PlanSummary.NO_PRODUCT_IN_CATALOG: "Bu kategoride katalogda ürün bulunamadı.",
    }[summary]


# ------------------------------------------------------------------ cihaz çözümleme, karşılaştırma
def get_device(db: Session, code: str) -> DeviceModel | None:
    return db.scalars(
        select(DeviceModel).where(DeviceModel.code == code, DeviceModel.is_active.is_(True))
    ).first()


def _name_matches(device: DeviceModel, needle: str) -> bool:
    keys = [_fold(device.code), _fold(device.model_code or ""), _fold(device.model)]
    return needle in keys[:2] or bool(keys[2] and (keys[2] in needle or needle in keys[2]))


def resolve_device(db: Session, text: str | None) -> DeviceModel | None:
    """Serbest metindeki cihaz adını kodla eşler (LLM değil; §5.6). Tek eşleşme yoksa None."""
    needle = _fold(text or "").strip()
    if len(needle) < 3:
        return None
    hits = [d for d in list_devices_all_active(db) if _name_matches(d, needle)]
    if hits:
        return hits[0] if len(hits) == 1 else None  # birden fazla: belirsiz (emin değilim)
    return _resolve_by_tokens(list_devices_all_active(db), needle)


_TOKEN = re.compile(r"[a-z0-9]+")


def _device_tokens(device: DeviceModel) -> set[str]:
    return set(_TOKEN.findall(_fold(f"{device.brand} {device.model} {device.model_code or ''}")))


def _longest_run(query_tokens: list[str], device_tokens: set[str]) -> int:
    """Sorgudaki ardışık, tümü cihaz adında geçen en uzun dizinin uzunluğu. Dizi en az 2 sözcük
    olmalı ve en az bir rakamlı sözcük (model no) içermeli: "hp" ya da "thinkpad" tek başına
    eşleşme sayılmaz."""
    best = 0
    for start in range(len(query_tokens)):
        for end in range(start + 1, len(query_tokens) + 1):
            run = query_tokens[start:end]
            if not set(run) <= device_tokens:
                break
            if len(run) >= 2 and any(any(ch.isdigit() for ch in tok) for tok in run):
                best = max(best, len(run))
    return best


def _resolve_by_tokens(devices: list[DeviceModel], needle: str) -> DeviceModel | None:
    """Kısmi ad ("HP ProBook 445 G9"): küçük harf, boşluk/tire farkı yok sayılır. En uzun
    eşleşen tek cihaz döner; beraberlikte None (belirsiz: kullanıcı listeden seçer)."""
    query_tokens = _TOKEN.findall(needle)
    scored = sorted(
        ((_longest_run(query_tokens, _device_tokens(d)), d.code, d) for d in devices),
        key=lambda item: (-item[0], item[1]),
    )
    if not scored or scored[0][0] < 2:
        return None
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        return None
    return scored[0][2]


@dataclass(frozen=True)
class CompareRow:
    product: Product
    verdict: str  # COMPATIBLE | INCOMPATIBLE | UNCERTAIN (kod kararı)
    reasons: tuple[str, ...]
    notes: tuple[str, ...]
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Comparison:
    device: DeviceModel | None
    category: str
    rows: tuple[CompareRow, ...]
    not_found: tuple[str, ...]
    spec_diff: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (alan, ürün başına değer)


def _spec_diff(products: list[Product]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Kayıtlı teknik alanlardan ürünler arasında FARKLI olanlar (FR-15); değerler DB'den."""
    specs = [p.specs or {} for p in products]
    diff = []
    for key in sorted({k for s in specs for k in s}):
        values = tuple("—" if s.get(key) is None else str(s[key]) for s in specs)
        if len(set(values)) > 1:
            diff.append((key, values))
    return tuple(diff)


def compare_products(db: Session, actor: User, *, device_code: str, codes: list[str]) -> Comparison:
    """2-4 ürünü fiyat, stok ve uyumluluk sonucuyla yan yana koyar (FR-15). Değerlerin tümü
    veritabanından ve motordan gelir. Katalogda olmayan kod uydurulmaz, ayrıca bildirilir."""
    require_signed_in(actor)
    present, missing = _select_compare_products(db, codes)
    category = present[0].category
    device = get_device(db, device_code)
    _, support = _engine_inputs(db, device, {p.code: p for p in present})
    rows = []
    for product in present:
        result = check_compatibility(
            category,
            device_specs(device) if device else None,
            product.specs or {},
            product_key=product.id,
            support=support,
        )
        rows.append(
            CompareRow(
                product,
                result.verdict.value,
                result.reasons,
                result.notes,
                result.missing_fields,
            )
        )
    return Comparison(device, category, tuple(rows), missing, _spec_diff(present))


def _select_compare_products(
    db: Session, codes: list[str]
) -> tuple[list[Product], tuple[str, ...]]:
    """(karşılaştırılacak aktif ürünler, katalogda bulunmayan kodlar); kurallar ihlalde hata."""
    unique = _unique_codes(codes)
    found = {p.code: p for p in db.scalars(select(Product).where(Product.code.in_(unique)))}
    active = {code: p for code, p in found.items() if p.is_active}
    present = [active[c] for c in unique if c in active]
    missing = tuple(c for c in unique if c not in active)
    _require_comparable(present)
    return present, missing


def _unique_codes(codes: list[str]) -> list[str]:
    unique = list(dict.fromkeys(c.strip().upper() for c in codes if c.strip()))
    if not 2 <= len(unique) <= 4:
        raise ValidationError("Karşılaştırma için 2 ile 4 ürün kodu gerekir.")
    return unique


def _require_comparable(present: list[Product]) -> None:
    if len(present) < 2:
        raise ValidationError("Karşılaştırmak için katalogda en az 2 ürün bulunmalı.")
    if len({p.category for p in present}) != 1:
        raise ValidationError("Yalnız aynı kategorideki ürünler karşılaştırılır.")


def list_devices_all_active(db: Session) -> list[DeviceModel]:
    return list(
        db.scalars(
            select(DeviceModel).where(DeviceModel.is_active.is_(True)).order_by(DeviceModel.code)
        )
    )


# ------------------------------------------------------- yönetici: oluşturma / pasife alma
SPEC_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")
MAX_SPEC_LINES = 60
DEFAULT_SOURCE = "Yönetici girişi"
CODE_NUMBER = re.compile(r"[0-9]+")


def _json_value(value: str, key: str) -> Any:
    """Liste/nesne değerleri (örn. ram_speeds_mts=[3200], storage_slots=[{...}]) JSON olarak okunur.

    Float yok (para dışında da kesinlik kaybı istemiyoruz); yalnız metin, tamsayı, true/false/null.
    """

    def reject_float(_: str) -> Any:
        raise ValueError("float")

    try:
        parsed = json.loads(value, parse_float=reject_float)
    except (ValueError, RecursionError) as exc:
        raise ValidationError(
            f"{key}: geçerli bir JSON liste/nesne olmalı (ondalık sayı yok)."
        ) from exc
    return parsed


def parse_specs(text: str) -> dict[str, Any]:
    """`anahtar=değer` satırları -> teknik alan sözlüğü (ADR-23).

    Boş değer ve `NULL` = bilinmiyor (None; motor BELİRSİZ der, tahmin yok). `yok` = bilinen
    yokluk (olduğu gibi). Tamsayı ve true/false çevrilir; diğerleri metin kalır. Float yok.
    """
    specs: dict[str, Any] = {}
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) > MAX_SPEC_LINES:
        raise ValidationError(f"En fazla {MAX_SPEC_LINES} teknik alan girilebilir.")
    for line in lines:
        key, value = _split_spec_line(line)
        if key in specs:
            raise ValidationError(f"Teknik alan tekrar ediyor: {key}")
        specs[key] = _spec_value(value, key)
    return specs


def _split_spec_line(line: str) -> tuple[str, str]:
    key, sep, value = line.partition("=")
    key, value = key.strip(), value.strip()
    if not sep or not SPEC_KEY.fullmatch(key):
        raise ValidationError(
            "Teknik alan 'anahtar=değer' biçiminde olmalı; anahtar küçük harf, rakam ve _ "
            f"içerir: {line[:40]}"
        )
    return key, value


def _spec_value(value: str, key: str) -> Any:
    if value == "" or value.upper() == "NULL":
        return None
    if value[0] in "[{":
        return _json_value(value, key)
    if value.isascii() and value.isdigit():
        return int(value)
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    return value[:200]


def _required_text(value: str, label: str, limit: int = 120) -> str:
    text = (value or "").strip()
    if not text or len(text) > limit:
        raise ValidationError(f"{label} 1-{limit} karakter olmalı.")
    return text


def _next_code(db: Session, prefix: str, model: type[Product] | type[DeviceModel]) -> str:
    highest = 0
    for (code,) in db.execute(select(model.code)):
        tail = code.removeprefix(f"{prefix}-")
        if code.startswith(f"{prefix}-") and CODE_NUMBER.fullmatch(tail):
            highest = max(highest, int(tail))
    return f"{prefix}-{highest + 1:02d}"


def create_product(factory: sessionmaker[Session], actor: User, form: dict[str, str]) -> str:
    """Yalnız yönetici. Yeni ürün: kod otomatik (PRD-NN), fiyat kuruş, stok tamsayı; denetlenir."""
    require_admin(actor)
    category = (form.get("category") or "").strip()
    if category not in CATEGORIES:
        raise ValidationError("Kategori listedeki değerlerden biri olmalı.")
    fields = {
        "brand": _required_text(form.get("brand", ""), "Marka"),
        "model": _required_text(form.get("model", ""), "Model"),
        "part_number": (form.get("part_number") or "").strip()[:80] or None,
        "category": category,
        "price_kurus": parse_price(form.get("price", "")),
        "stock": parse_stock(form.get("stock", "")),
        "specs": parse_specs(form.get("specs", "")),
        "source_url": (form.get("source_url") or "").strip()[:300] or DEFAULT_SOURCE,
    }
    with write_transaction(factory) as db:
        code = _next_code(db, "PRD", Product)
        db.add(Product(code=code, **fields))
        db.add(
            CatalogEvent(
                user_id=actor.id, entity="PRODUCT", code=code, action="CREATE", detail=fields
            )
        )
        return code


def create_device(factory: sessionmaker[Session], actor: User, form: dict[str, str]) -> str:
    """Yalnız yönetici. Yeni cihaz modeli; boş teknik alan = bilinmiyor (BELİRSİZ kalır)."""
    require_admin(actor)
    device_type = (form.get("device_type") or "").strip()
    if device_type not in DEVICE_TYPES:
        raise ValidationError("Cihaz türü listedeki değerlerden biri olmalı.")
    fields = {
        "device_type": device_type,
        "brand": _required_text(form.get("brand", ""), "Marka"),
        "model": _required_text(form.get("model", ""), "Model"),
        "model_code": (form.get("model_code") or "").strip()[:80] or None,
        "specs": parse_specs(form.get("specs", "")),
        "source_url": (form.get("source_url") or "").strip()[:300] or DEFAULT_SOURCE,
    }
    with write_transaction(factory) as db:
        code = _next_code(db, "DEV", DeviceModel)
        db.add(DeviceModel(code=code, **fields))
        db.add(
            CatalogEvent(
                user_id=actor.id, entity="DEVICE", code=code, action="CREATE", detail=fields
            )
        )
        return code


def set_active(
    factory: sessionmaker[Session], actor: User, entity: str, code: str, active: bool
) -> bool:
    """Yalnız yönetici. Pasife alma/yeniden etkinleştirme; satır silinmez, geçmiş bozulmaz.

    Değişiklik olduysa True. Pasif ürün/cihaz listelerde, aramada ve yeni tekliflerde yoktur;
    eski servis kayıtları ve teklifler ona bağlı kalmaya devam eder.
    """
    require_admin(actor)
    if entity not in ("PRODUCT", "DEVICE"):
        raise ValidationError("Geçersiz kayıt türü.")
    model = Product if entity == "PRODUCT" else DeviceModel
    with write_transaction(factory) as db:
        row = db.scalars(select(model).where(model.code == code)).first()
        if row is None:
            raise NotFoundError("Kayıt bulunamadı.")
        if row.is_active == active:
            return False
        row.is_active = active
        db.add(
            CatalogEvent(
                user_id=actor.id,
                entity=entity,
                code=code,
                action="REACTIVATE" if active else "DEACTIVATE",
            )
        )
        return True


def list_inactive(db: Session, actor: User) -> tuple[list[Product], list[DeviceModel]]:
    require_admin(actor)
    products = db.scalars(
        select(Product).where(Product.is_active.is_(False)).order_by(Product.code)
    )
    devices = db.scalars(
        select(DeviceModel).where(DeviceModel.is_active.is_(False)).order_by(DeviceModel.code)
    )
    return list(products), list(devices)


def recent_events(db: Session, actor: User, limit: int = 10) -> list[CatalogEvent]:
    require_admin(actor)
    return list(db.scalars(select(CatalogEvent).order_by(CatalogEvent.id.desc()).limit(limit)))
