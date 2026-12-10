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
    config.addinivalue_line("markers", "level(name): unit | integration | system | nfr")


def pytest_collection_modifyitems(items):
    """TC işaretsiz test: yerelde uyarı, CI'da hata (QA planı: ID'siz test başarısız sayılır)."""
    missing = [i.nodeid for i in items if i.get_closest_marker("tc") is None]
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
    _results.append(
        {
            "tc_id": tc.args[0],
            "req": list(req.args) if req else [],
            "level": level.args[0] if level else None,
            "outcome": _outcome(report),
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


@pytest.fixture
def app(config):
    from app.main import create_app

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
