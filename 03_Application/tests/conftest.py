"""Ortak test altyapısı: geçici DB, uygulama, marker kuralları ve results.json kaydı."""

from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import warnings
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

RESULTS_FILE = Path(__file__).resolve().parent.parent / "results.json"
_results: list[dict] = []


# --------------------------------------------------------------------------- marker'lar
def pytest_configure(config):
    config.addinivalue_line("markers", "tc(id): test case kimliği, örn. TC-U-01")
    config.addinivalue_line("markers", "req(*ids): ilgili gereksinim/iş kuralı kimlikleri")
    config.addinivalue_line(
        "markers",
        "supporting(reason): Test_Cases.xlsx'te karşılığı olmayan yardımcı test; TC açılmaz, "
        "results.json'a yazılmaz",
    )
    config.addinivalue_line("markers", "level(name): unit | integration | system | nfr")
    config.addinivalue_line(
        "markers",
        "slow: gerçek zaman bekleyen test (örn. 60 sn AI zaman aşımı); -m 'not slow' ile atlanır",
    )
    config.addinivalue_line(
        "markers",
        "partial(reason): TC adımlarının yalnız bir kısmı koşar; sonuç Pass değil Partial",
    )


def pytest_collection_modifyitems(items):
    """TC işaretsiz test: yerelde uyarı, CI'da hata (QA planı: ID'siz test başarısız sayılır)."""
    missing = [
        i.nodeid
        for i in items
        if i.get_closest_marker("tc") is None and i.get_closest_marker("supporting") is None
    ]
    if not missing:
        return
    message = "tc marker'ı olmayan testler: " + ", ".join(missing)
    if os.environ.get("CI"):
        raise pytest.UsageError(message)
    warnings.warn(message, stacklevel=1)


# --------------------------------------------------------------------------- results.json
def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], capture_output=True, text=True, check=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _outcome(report) -> str:
    if report.when == "call":
        return {"passed": "Pass", "failed": "Fail", "skipped": "Not Run"}[report.outcome]
    if report.outcome == "failed":  # kurulum veya temizlik hatası: test koşamadı
        return "Blocked"
    return "Not Run"  # kurulumda atlandı


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    tc = item.get_closest_marker("tc")
    if tc is None:
        return
    is_final = report.when == "call" or (report.when == "setup" and report.outcome != "passed")
    if not is_final:
        return
    req = item.get_closest_marker("req")
    level = item.get_closest_marker("level")
    partial = item.get_closest_marker("partial")
    result = _outcome(report)
    if partial is not None and result == "Pass":
        result = "Partial"  # koşan adımlar geçti ama TC'nin tamamı koşmadı: Pass sayılmaz
    _results.append(
        {
            "tc_id": tc.args[0],
            "req": list(req.args) if req else [],
            "level": level.args[0] if level else None,
            "outcome": result,
            "partial_reason": partial.args[0] if partial else None,
            "duration_s": round(report.duration, 4),
            "nodeid": item.nodeid,
        }
    )


def pytest_sessionfinish(session):
    if not _results:
        return
    commit = os.environ.get("GITHUB_SHA") or _git("rev-parse", "HEAD") or "unknown"
    version = _git("describe", "--tags", "--abbrev=0") or "dev"
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    rows = [{**r, "commit": commit, "version": version, "timestamp": stamp} for r in _results]
    RESULTS_FILE.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- fikstürler
@pytest.fixture
def config(tmp_path):
    from app.config import Config

    return Config(
        app_env="test",
        secret_key=secrets.token_urlsafe(32),
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
    )


@pytest.fixture(scope="session")
def _seed_template(tmp_path_factory):
    """Seed bir kez çalışır (20 argon2 özeti yavaştır); testler bu veritabanının kopyasını alır.
    Parolalar yalnız bellekte (SeedResult) tutulur, dosyaya yazılmaz."""
    from app.db import Base, make_engine, make_write_session_factory
    from app.services.seed import seed_database

    path = tmp_path_factory.mktemp("seed") / "template.db"
    engine = make_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    result = seed_database(make_write_session_factory(engine))
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    engine.dispose()
    return SimpleNamespace(path=path, result=result)


@pytest.fixture
def app(config, request):
    import shutil

    from app.main import create_app

    if "seeded" in request.fixturenames or "seeded_session" in request.fixturenames:
        template = request.getfixturevalue("_seed_template")
        shutil.copy(template.path, config.database_url.removeprefix("sqlite:///"))
    return create_app(config)


@pytest.fixture
def new_client(app):
    """Her çağrıda çerezleri ayrı yeni bir tarayıcı oturumu döner."""

    def factory() -> TestClient:
        return TestClient(app, follow_redirects=False)

    return factory


@pytest.fixture
def make_user(app):
    """Veritabanında kullanıcı kurar; parola her seferinde rastgele üretilir."""
    from app.models import User
    from app.security import generate_temp_password, hash_password

    def factory(role="CUSTOMER", must_change=False, is_active=True):
        password = generate_temp_password()
        email = f"{secrets.token_hex(4)}@example.com"
        with app.state.session_factory() as db:
            user = User(
                email=email,
                password_hash=hash_password(password),
                role=role,
                full_name="Test Kullanıcı",
                must_change_password=must_change,
                is_active=is_active,
            )
            db.add(user)
            db.commit()
            return SimpleNamespace(id=user.id, email=email, role=role, password=password)

    return factory


_TOKEN_RE = re.compile(r'name="csrf_token"\s+value="([^"]+)"')


@pytest.fixture
def csrf_from():
    """Verilen sayfadaki gizli CSRF alanını okur."""

    def read(client, path: str) -> str:
        page = client.get(path)
        found = _TOKEN_RE.search(page.text)
        assert found, f"{path} sayfasında csrf_token alanı yok"
        return found.group(1)

    return read


@pytest.fixture
def login(csrf_from):
    def do_login(client, email: str, password: str):
        token = csrf_from(client, "/login")
        return client.post(
            "/login", data={"email": email, "password": password, "csrf_token": token}
        )

    return do_login


# ------------------------------------------------------------------ servis akışı yardımcıları
class Flow:
    """Testlerde servis akışını hızlıca kurmak için: gerçek servis fonksiyonlarını çağırır."""

    def __init__(self, app, make_user):
        self.app = app
        self.factory = app.state.write_session_factory
        self._make_user = make_user
        self.staff = make_user("TECHNICIAN")
        self.admin = make_user("ADMIN")

    def user_by_email(self, email):
        from sqlalchemy import select

        from app.models import User

        with self.app.state.session_factory() as db:
            return db.scalars(select(User).where(User.email == email)).one()

    def product(self, code="PRD-T1", price_kurus=75_000, stock=5, category="RAM"):
        from app.models import Product

        with self.app.state.session_factory() as db:
            db.add(
                Product(
                    code=code,
                    brand="Sentetik",
                    model=code,
                    category=category,
                    price_kurus=price_kurus,
                    stock=stock,
                    specs=None,
                    source_url="test",
                )
            )
            db.commit()
        return code

    def create(self, email=None, fault="Ekran açılmıyor, siyah kalıyor"):
        from app.services.service_flow import DeviceInfo, NewCustomer, create_request

        email = email or f"{secrets.token_hex(4)}@example.com"
        result = create_request(
            self.factory,
            self.staff,
            NewCustomer("Test", "Müşteri", "05320000000", email),
            DeviceInfo("laptop", "Marka", "Model", "SN-001"),
            fault,
            "2027-01-15",
        )
        return SimpleNamespace(
            tracking_no=result.tracking_no,
            email=email,
            temp_password=result.temp_password,
            customer=self.user_by_email(email),
        )

    def activate(self, record):
        """Müşteriyi parola değişimi yapmış gibi hazırlar; yeni (rastgele) parolayı döner."""
        from app.models import User
        from app.security import generate_temp_password, hash_password

        password = generate_temp_password()
        with self.app.state.session_factory() as db:
            user = db.get(User, record.customer.id)
            user.password_hash = hash_password(password)
            user.must_change_password = False
            db.commit()
        return password

    def history_row(self, category, final_kurus, days, status="DELIVERED", device_type="laptop"):
        """Geçmiş analizi için sentetik tamamlanmış kayıt (ARCH: is_synthetic=true)."""
        from sqlalchemy import select

        from app.models import ServiceRequest

        record = self.create()
        with self.app.state.session_factory() as db:
            row = db.scalars(
                select(ServiceRequest).where(ServiceRequest.tracking_no == record.tracking_no)
            ).one()
            row.fault_category, row.status, row.device_type = category, status, device_type
            row.final_amount_kurus = final_kurus
            row.created_at = "2026-01-10T09:00:00+00:00"
            row.completed_at = f"2026-01-{10 + days:02d}T09:00:00+00:00"
            row.is_synthetic = True
            db.commit()
        return record.tracking_no

    def to_awaiting(self, record, lines=None, labor=50_000, bp=1000):
        from app.services import service_flow as sf

        sf.start_diagnosis(self.factory, self.staff, record.tracking_no)
        sf.create_quote(
            self.factory, self.staff, record.tracking_no, lines or [], labor, bp, submit=True
        )
        return record

    def to_approved(self, record, lines=None, labor=50_000, bp=1000):
        from app.services import service_flow as sf

        self.to_awaiting(record, lines, labor, bp)
        sf.customer_approve(self.factory, record.customer, record.tracking_no)
        return record

    def status_of(self, tracking_no):
        from sqlalchemy import select

        from app.models import ServiceRequest

        with self.app.state.session_factory() as db:
            return db.scalars(
                select(ServiceRequest.status).where(ServiceRequest.tracking_no == tracking_no)
            ).one()

    def counts(self):
        from sqlalchemy import func, select

        from app import models

        tables = [
            models.User,
            models.Customer,
            models.ServiceRequest,
            models.StatusHistory,
            models.Quote,
            models.QuoteLine,
            models.ServicePart,
            models.Payment,
        ]
        with self.app.state.session_factory() as db:
            return {t.__tablename__: db.scalar(select(func.count()).select_from(t)) for t in tables}


class Seeded:
    """Gerçek seed ile kurulmuş uygulama; hesap parolaları yalnız bellekte (SeedResult)."""

    def __init__(self, app, result):
        self.app, self.result = app, result
        self._by_email = {c.email: c for c in result.credentials}

    def credential(self, role, index=1):
        local = {"ADMIN": "yonetici", "TECHNICIAN": "teknisyen", "CUSTOMER": "musteri"}[role]
        suffix = f"{index:02d}" if role == "CUSTOMER" else str(index)
        return self._by_email[f"{local}{suffix}@seed.test"]


@pytest.fixture
def seeded(app, _seed_template):
    """Seed'li veritabanı (kopya): hesaplar ve parolalar `result.credentials` içindedir."""
    return Seeded(app, _seed_template.result)


@pytest.fixture
def seeded_session(seeded, new_client, login):
    """Seed hesabıyla oturum açmış istemci üretir: seeded_session("ADMIN")."""

    def factory(role, index=1):
        client = new_client()
        cred = seeded.credential(role, index)
        assert login(client, cred.email, cred.password).status_code == 303
        return client

    return factory


@pytest.fixture
def flow(app, make_user):
    return Flow(app, make_user)


@pytest.fixture(autouse=True)
def _clear_fault_injector():
    """Her testten sonra hata enjeksiyonu kancasını temizler."""
    from app.services import hooks

    yield
    hooks.injector = None


class AiEnv:
    """AI hattını seed'li veritabanında çalıştırır: `ask(rol, sorgu, ...)`."""

    def __init__(self, app, seeded):
        from app.ai.clock import VirtualClock
        from app.ai.providers import FakeClient

        self.app, self.seeded = app, seeded
        self.clock = VirtualClock()
        self.fake = FakeClient(self.clock)

    def user(self, role, index=1):
        from sqlalchemy import select

        from app.models import User

        cred = self.seeded.credential(role, index)
        with self.app.state.session_factory() as db:
            return db.scalars(select(User).where(User.email == cred.email)).one()

    def ask(self, role, query, device="", client=None, index=1, timeout=55.0, names=()):
        import asyncio

        from app.ai.pipeline import run_ai
        from app.ai.readonly import read_only_session

        user = self.user(role, index)
        with read_only_session(self.app.state.session_factory) as db:
            return asyncio.run(
                run_ai(
                    db,
                    self.app.state.write_session_factory,
                    user,
                    query,
                    device_code=device,
                    client=client or self.fake,
                    clock=self.clock,
                    total_timeout_s=timeout,
                    known_names=names,
                )
            )

    def audit_rows(self):
        from sqlalchemy import select

        from app.models import AiAuditLog

        with self.app.state.session_factory() as db:
            return list(db.scalars(select(AiAuditLog).order_by(AiAuditLog.id)))


@pytest.fixture
def ai(app, seeded):
    return AiEnv(app, seeded)
