"""Başlangıç verisi: katalog (JSON), örnek hesaplar ve sentetik servis geçmişi.

Kurallar (seed_requirements.md):
- Katalog `seed_data/catalog.json`'dan gelir (Excel'den `tools/xlsx_to_json.py` üretir).
- 20 hesap: 2 yönetici, 5 teknisyen, 13 müşteri. Parolalar burada üretilir ve YALNIZ
  çağırana döner; dosyaya, loga veya veritabanına açık metin yazılmaz.
- 50 geçmiş servis kaydı, sabit tohumla; hepsi sentetik (`is_synthetic`), gerçek kişi yok.
- Idempotent: aynı kod/e-posta/takip no varsa atlanır; tekrar çalıştırınca çift kayıt olmaz.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.pricing import QuoteLine as PricedLine
from app.domain.pricing import calculate_quote
from app.domain.tracking import format_tracking_no
from app.models import (
    Customer,
    DeviceCpuSupport,
    DeviceModel,
    Product,
    Quote,
    QuoteLine,
    ServiceRequest,
    User,
)
from app.security import generate_temp_password, hash_password
from app.services.uow import write_transaction

CATALOG_PATH = Path(__file__).resolve().parents[1] / "seed_data" / "catalog.json"
SEED = 20261210  # sabit tohum: her çalıştırmada aynı 50 kayıt
ADMINS, TECHNICIANS, CUSTOMERS = 2, 5, 13
HISTORY_COUNT = 50
EMAIL_DOMAIN = "seed.test"  # ayrılmış .test alan adı: gerçek bir adrese gitmez

# Geçmiş analizi için bilinçli dağılım (seed_requirements.md "Geçmiş servis kaydı")
THREE_CATEGORY = "EKRAN_KARTI_GOSTERIM"  # tam 3 dolu kayıt: 1000/1500/2000 TL, 1/2/3 gün
TWO_CATEGORY = "GUC_PSU"  # tam 2 kayıt
ZERO_CATEGORY = "SOGUTMA"  # 0 kayıt
OTHER_CATEGORIES = ("RAM_BELLEK", "DEPOLAMA", "ISLEMCI_ANAKART", "YAZILIM_OS", "DIGER")
FAULT_TEXTS = {
    "RAM_BELLEK": "Bellek hatası nedeniyle bilgisayar rastgele kapanıyor",
    "DEPOLAMA": "Disk yavaş çalışıyor ve dosyalara erişilemiyor",
    "ISLEMCI_ANAKART": "Bilgisayar güç düğmesine basınca açılmıyor",
    "YAZILIM_OS": "İşletim sistemi açılışta mavi ekran veriyor",
    "DIGER": "Cihaz beklenmedik biçimde donuyor ve yeniden başlıyor",
    THREE_CATEGORY: "Ekran görüntüsü gelmiyor, cihaz açılıyor ama ekran siyah",
    TWO_CATEGORY: "Güç kaynağı arızası nedeniyle cihaz hiç açılmıyor",
}


@dataclass(frozen=True)
class Credential:
    email: str
    role: str
    password: str  # yalnız ekrana bir kez yazılır


@dataclass
class SeedResult:
    credentials: list[Credential] = field(default_factory=list)
    devices_added: int = 0
    products_added: int = 0
    cpu_support_added: int = 0
    users_added: int = 0
    services_added: int = 0


def load_catalog(path: Path = CATALOG_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------ katalog
def seed_catalog(db: Session, data: dict[str, Any], result: SeedResult) -> None:
    """Var olan kod atlanır (yönetici fiyat/stok düzeltmesi seed ile ezilmez)."""
    devices = {d.code: d for d in db.scalars(select(DeviceModel))}
    for item in data["devices"]:
        if item["code"] in devices:
            continue
        device = DeviceModel(
            code=item["code"],
            device_type=item["device_type"],
            brand=item["brand"],
            model=item["model"],
            model_code=item["model_code"],
            specs=item["specs"],
            source_url=item["source_url"],
            source_url_2=item["source_url_2"],
            crosscheck_url=item["crosscheck_url"],
            accessed_on=item["accessed_on"],
            notes=item["notes"],
        )
        db.add(device)
        devices[item["code"]] = device
        result.devices_added += 1
    products = {p.code: p for p in db.scalars(select(Product))}
    for item in data["products"]:
        if item["code"] in products:
            continue
        product = Product(
            code=item["code"],
            brand=item["brand"],
            model=item["model"],
            part_number=item["part_number"],
            category=item["category"],
            price_kurus=item["price_kurus"],
            stock=item["stock"],
            specs=item["specs"],
            source_url=item["source_url"],
            accessed_on=item["accessed_on"],
            notes=item["notes"],
            is_active=True,
        )
        db.add(product)
        products[item["code"]] = product
        result.products_added += 1
    db.flush()
    existing = {(s.device_id, s.product_id) for s in db.scalars(select(DeviceCpuSupport))}
    for item in data["cpu_support"]:
        key = (devices[item["device"]].id, products[item["product"]].id)
        if key in existing:
            continue
        db.add(
            DeviceCpuSupport(
                device_id=key[0],
                product_id=key[1],
                min_bios_version=item["min_bios_version"],
                source_url=item["source_url"],
                accessed_on=item["accessed_on"],
                notes=item["notes"],
            )
        )
        result.cpu_support_added += 1
    db.flush()


# ------------------------------------------------------------------------------ hesaplar
def _account_plan() -> list[tuple[str, str, str]]:
    plan = [(f"yonetici{i}", "ADMIN", f"Yönetici {i}") for i in range(1, ADMINS + 1)]
    plan += [(f"teknisyen{i}", "TECHNICIAN", f"Teknisyen {i}") for i in range(1, TECHNICIANS + 1)]
    plan += [(f"musteri{i:02d}", "CUSTOMER", f"Müşteri {i:02d}") for i in range(1, CUSTOMERS + 1)]
    return [(f"{local}@{EMAIL_DOMAIN}", role, name) for local, role, name in plan]


def seed_accounts(db: Session, result: SeedResult) -> None:
    """Yeni hesaplara parola üretir; var olan hesaba dokunmaz (parolası yeniden üretilmez)."""
    existing = {u.email: u for u in db.scalars(select(User))}
    for number, (email, role, name) in enumerate(_account_plan()):
        if email in existing:
            continue
        password = generate_temp_password()
        # Yalnız ilk müşteri geçici parolayla başlar (ilk giriş akışı testi).
        first_customer = role == "CUSTOMER" and email.startswith("musteri01@")
        user = User(
            email=email,
            password_hash=hash_password(password),
            role=role,
            full_name=name,
            must_change_password=first_customer,
        )
        db.add(user)
        db.flush()
        if role == "CUSTOMER":
            index = number - ADMINS - TECHNICIANS + 1
            db.add(
                Customer(
                    user_id=user.id,
                    first_name="Müşteri",
                    last_name=f"Sentetik{index:02d}",
                    phone=f"0500000{index:04d}",  # geçersiz/sahte numara aralığı
                    email=email,
                )
            )
        result.credentials.append(Credential(email, role, password))
        result.users_added += 1
    db.flush()


# ------------------------------------------------------------------------------ servis geçmişi
@dataclass(frozen=True)
class _Planned:
    category: str
    status: str
    final_kurus: int | None
    days: int | None


def _history_plan(rng: random.Random) -> list[_Planned]:
    rows = [
        _Planned(THREE_CATEGORY, "DELIVERED", 100_000, 1),
        _Planned(THREE_CATEGORY, "DELIVERED", 150_000, 2),
        _Planned(THREE_CATEGORY, "DELIVERED", 200_000, 3),
        _Planned(TWO_CATEGORY, "DELIVERED", 80_000, 2),
        _Planned(TWO_CATEGORY, "DELIVERED", 120_000, 4),
    ]
    rest = HISTORY_COUNT - len(rows)  # 45
    for i in range(rest):
        category = OTHER_CATEGORIES[i % len(OTHER_CATEGORIES)]
        cost, days = rng.randrange(30, 400) * 1000, rng.randint(1, 9)
        if i < 33:
            rows.append(_Planned(category, "DELIVERED", cost, days))
        elif i < 36:  # maliyeti boş (analizden hariç tutma testi)
            rows.append(_Planned(category, "DELIVERED", None, days))
        elif i < 39:  # süresi boş
            rows.append(_Planned(category, "DELIVERED", cost, None))
        else:  # tamirsiz iade: analize girmemeli
            rows.append(_Planned(category, "RETURNED_UNREPAIRED", None, days))
    return rows


def seed_history(db: Session, result: SeedResult) -> None:
    """50 sentetik kayıt. Takip no'lar gün bazlı sıralıdır ve her çalıştırmada aynıdır;
    veritabanında var olan numara atlanır (idempotans)."""
    rng = random.Random(SEED)  # nosec B311  # noqa: S311 (güvenlik dışı; sabit tohumlu test verisi)
    customers = list(db.scalars(select(Customer).order_by(Customer.id)))
    devices = list(db.scalars(select(DeviceModel).order_by(DeviceModel.id)))
    if not customers or not devices:
        return
    existing = set(db.scalars(select(ServiceRequest.tracking_no)))
    base, per_day = date(2026, 2, 1), {}
    for index, planned in enumerate(_history_plan(rng)):
        day = base + timedelta(days=rng.randrange(0, 200))
        device = devices[rng.randrange(len(devices))]
        per_day[day] = per_day.get(day, 0) + 1
        tracking_no = format_tracking_no(day, per_day[day])
        if tracking_no in existing:
            continue
        created = datetime(day.year, day.month, day.day, 9, tzinfo=UTC)
        completed = created + timedelta(days=planned.days) if planned.days is not None else None
        db.add(
            ServiceRequest(
                tracking_no=tracking_no,
                customer_id=customers[index % len(customers)].id,
                device_model_id=device.id,
                device_type=device.device_type,
                brand=device.brand,
                model=device.model,
                fault_category=planned.category,
                fault_description=FAULT_TEXTS[planned.category],
                status=planned.status,
                final_amount_kurus=planned.final_kurus,
                created_at=created.isoformat(timespec="seconds"),
                updated_at=(completed or created).isoformat(timespec="seconds"),
                completed_at=completed.isoformat(timespec="seconds") if completed else None,
                is_synthetic=True,
            )
        )
        result.services_added += 1
    db.flush()


PENDING_TRACKING_NO = "SRV-20261205-00001"


def seed_pending_quote(db: Session, result: SeedResult) -> None:
    """Bir müşterinin yanıt bekleyen teklifi var (kullanılabilirlik görev 2)."""
    if db.scalar(
        select(ServiceRequest.id).where(ServiceRequest.tracking_no == PENDING_TRACKING_NO)
    ):
        return
    customer = db.scalars(select(Customer).order_by(Customer.id).offset(1)).first()
    staff = db.scalars(select(User).where(User.role == "TECHNICIAN").order_by(User.id)).first()
    product = db.scalars(select(Product).where(Product.code == "PRD-01")).first()
    if customer is None or staff is None or product is None:
        return
    service = ServiceRequest(
        tracking_no=PENDING_TRACKING_NO,
        customer_id=customer.id,
        device_type="laptop",
        brand="Sentetik",
        model="Teklif Bekleyen Cihaz",
        fault_category="RAM_BELLEK",
        fault_description="Bellek yükseltmesi için teklif hazırlandı, onay bekleniyor",
        status="AWAITING_APPROVAL",
        assigned_technician_id=staff.id,
        created_at="2026-12-05T09:00:00+00:00",
        updated_at="2026-12-05T09:00:00+00:00",
        is_synthetic=True,
    )
    db.add(service)
    db.flush()
    totals = calculate_quote([PricedLine(product.price_kurus, 1)], 50_000, 0)
    quote = Quote(
        service_id=service.id,
        labor_kurus=totals.labor_kurus,
        discount_bp=0,
        subtotal_kurus=totals.subtotal_kurus,
        final_kurus=totals.final_kurus,
        status="PENDING",
        is_current=True,
        created_by=staff.id,
        created_at="2026-12-05T10:00:00+00:00",
    )
    db.add(quote)
    db.flush()
    db.add(
        QuoteLine(
            quote_id=quote.id, product_id=product.id, qty=1, unit_price_kurus=product.price_kurus
        )
    )
    result.services_added += 1


def seed_database(
    factory: sessionmaker[Session], catalog: dict[str, Any] | None = None
) -> SeedResult:
    """Tek transaction: hata olursa hiçbir şey yazılmaz. `factory` = yazma oturum fabrikası."""
    data = catalog if catalog is not None else load_catalog()
    result = SeedResult()
    with write_transaction(factory) as db:
        seed_catalog(db, data, result)
        seed_accounts(db, result)
        seed_history(db, result)
        seed_pending_quote(db, result)
    return result
