"""TC-N-04 (NFR-04): uygulama süreci durdurulup yeniden başlatılınca veri korunur.

Gerçek `uvicorn` alt süreci başlatılır, sert kapatılır (terminate), aynı dosya veritabanıyla yeniden
başlatılır. Süreç içi yeniden oluşturma değil, işletim sistemi süreci yeniden başlar.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx2 as httpx  # requirements-dev.txt: httpx2
import pytest
from sqlalchemy import func, select

from app.models import Payment, Product, Quote, ServicePart, ServiceRequest, StatusHistory
from app.services import service_flow as sf

pytestmark = [pytest.mark.level("nfr")]

ROOT = Path(__file__).resolve().parents[2]
SECRET = re.compile(r'class="secret">([^<]+)<')
CSRF = re.compile(r'name="csrf_token"\s+value="([^"]+)"')


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Server:
    """Gerçek uvicorn süreci (aynı veritabanı dosyası, rastgele gizli anahtar, AI kapalı)."""

    def __init__(self, db_path: Path):
        self.port = _free_port()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GROQ_", "LLM_"))}
        env.update(
            PYTHONPATH=str(ROOT / "src"),
            PYTHONUTF8="1",
            APP_ENV="test",
            SECRET_KEY="nfr04-" + os.urandom(16).hex(),
            DATABASE_URL=f"sqlite:///{db_path}",
            LLM_PROVIDER="rules",
        )
        self.proc = subprocess.Popen(  # noqa: S603 - sabit komut, test ortamı
            [sys.executable, "-m", "uvicorn", "--factory", "app.main:create_app",
             "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning"],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        self.base = f"http://127.0.0.1:{self.port}"
        self._wait_ready()

    def _wait_ready(self) -> None:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"sunucu başlamadı (çıkış kodu {self.proc.returncode})")
            try:
                if httpx.get(f"{self.base}/health", timeout=2).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.3)
        raise RuntimeError("sunucu 60 sn içinde hazır olmadı")

    def kill(self) -> None:
        """Sert kapatma (TerminateProcess/SIGTERM): temiz kapanış ayarı yok."""
        self.proc.terminate()
        self.proc.wait(timeout=20)

    def client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base, timeout=30, follow_redirects=False)


def _login(client: httpx.Client, email: str, password: str) -> httpx.Response:
    token = CSRF.search(client.get("/login").text).group(1)
    return client.post("/login", data={"email": email, "password": password, "csrf_token": token})


def _snapshot(app) -> dict:
    """Tüm kritik tabloların içeriği (durum, tutar, stok, parça, ödeme, geçmiş)."""
    app.state.engine.dispose()
    with app.state.session_factory() as db:
        return {
            "services": sorted(
                (s.tracking_no, s.status, s.final_amount_kurus)
                for s in db.scalars(select(ServiceRequest))
            ),
            "quotes": sorted(
                (q.service_id, q.final_kurus, q.status, q.is_current)
                for q in db.scalars(select(Quote))
            ),
            "parts": sorted(
                (p.service_id, p.product_id, p.qty) for p in db.scalars(select(ServicePart))
            ),
            "payments": sorted((p.service_id, p.amount_kurus) for p in db.scalars(select(Payment))),
            "stock": sorted((p.code, p.stock) for p in db.scalars(select(Product))),
            "history": db.scalar(select(func.count()).select_from(StatusHistory)),
        }


@pytest.mark.tc("TC-N-04")
@pytest.mark.req("NFR-04", "FR-03")
def test_records_survive_a_hard_process_restart(seeded, flow, app):
    # 1) Üç farklı durumda servis (RECEIVED, APPROVED, DELIVERED); stok, teklif, parça, ödeme
    part = flow.product("PRD-N4", price_kurus=75_000, stock=9)
    received = flow.create()
    approved = flow.to_approved(flow.create(), lines=[(part, 1)])
    delivered = flow.to_approved(flow.create(), lines=[(part, 1)])
    sf.start_repair(flow.factory, flow.staff, delivered.tracking_no)
    sf.use_part(flow.factory, flow.staff, delivered.tracking_no, part, 1)
    sf.record_payment(flow.factory, flow.staff, delivered.tracking_no, 112_500)
    sf.mark_ready(flow.factory, flow.staff, delivered.tracking_no)
    sf.deliver(flow.factory, flow.staff, delivered.tracking_no)
    assert flow.status_of(received.tracking_no) == "RECEIVED"
    assert flow.status_of(approved.tracking_no) == "APPROVED"
    assert flow.status_of(delivered.tracking_no) == "DELIVERED"
    app.state.engine.dispose()

    db_path = Path(app.state.config.database_url.removeprefix("sqlite:///"))
    first = Server(db_path)
    try:
        # 2) çalışan süreç üzerinden yeni kayıt: yazma gerçekten o sürecin içinde olur
        staff = seeded.credential("TECHNICIAN", 1)
        with first.client() as http:
            assert _login(http, staff.email, staff.password).status_code == 303
            token = CSRF.search(http.get("/services/new").text).group(1)
            created = http.post(
                "/services/new",
                data={
                    "csrf_token": token,
                    "first_name": "Yeniden", "last_name": "Başlat",
                    "phone": "05320004444", "email": "restart@example.com",
                    "device_type": "laptop", "brand": "Marka", "model": "Model",
                    "serial_no": "SN-NFR04", "fault_description": "Ekran titriyor ve kapanıyor",
                    "expected_delivery_date": "2027-01-20",
                },
            )  # fmt: skip
            assert created.status_code == 200, created.text[:200]
            via_http = re.search(r"SRV-\d{8}-\d{5}", created.text).group(0)
            temp_password = SECRET.search(created.text).group(1)
            page_before = http.get(f"/services/{via_http}").text
    finally:
        first.kill()  # 3) süreç durdurulur
    before = _snapshot(app)
    assert any(row[0] == via_http for row in before["services"])
    assert len(before["services"]) >= 4 and before["payments"] and before["parts"]

    second = Server(db_path)  # 4) süreç yeniden başlatılır
    assert first.proc.returncode is not None and first.proc.pid != second.proc.pid
    try:
        # 5) kayıtlar yeniden okunur: veritabanı içeriği ve HTTP görünümü aynı
        assert _snapshot(app) == before
        with second.client() as http:
            assert _login(http, staff.email, staff.password).status_code == 303
            for record, expected in (
                (received, "RECEIVED"),
                (approved, "APPROVED"),
                (delivered, "DELIVERED"),
            ):
                assert http.get(f"/services/{record.tracking_no}").status_code == 200
                assert flow.status_of(record.tracking_no) == expected
            again = http.get(f"/services/{via_http}").text
        strip = lambda html: CSRF.sub("", html)  # noqa: E731 - oturuma özgü belirteç farklıdır
        assert strip(again) == strip(page_before)
        # parola özeti de korunur: yeni sürece geçici parolayla giriş yapılabilir
        with second.client() as http:
            response = _login(http, "restart@example.com", temp_password)
            assert (
                response.status_code == 303 and response.headers["location"] == "/password/change"
            )
    finally:
        second.kill()
