"""TC-N-07 (NFR-07): AI gecikmesi 59 sn ve 61 sn iken kullanıcı en geç 60 sn'de bilgilendirilir.

GERÇEK saat kullanılır (sahte/sanal saat ölçüm sayılmaz): sağlayıcı gerçekten `asyncio.sleep` ile
bekler, süre `time.monotonic` ile istemci tarafında ölçülür. Üç istek aynı anda başlar, bu yüzden
toplam bekleme ≈ en uzun bütçe (≈ 55 sn). Yavaş olduğu için `slow` işaretlidir
(`pytest -m "not slow"` ile atlanır; atlanırsa TC-N-07 results.json'a yazılmaz → Not Run).
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from typing import Any

import pytest

from app.ai.providers import FakeClient

pytestmark = [pytest.mark.level("nfr"), pytest.mark.slow]

TOKEN = re.compile(r'name="csrf_token"\s+value="([^"]+)"')
LIMIT_S = 60.0  # NFR-07: kullanıcı en geç 60 sn'de bilgilendirilir


class DelayByQuery(FakeClient):
    """Sorgudaki 'GECIKME-<sn>' etiketine göre GERÇEKTEN bekler, sonra normal niyeti döndürür."""

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        wait = float(re.search(r"GECIKME-(\d+)", query).group(1))
        await asyncio.sleep(wait)  # sanal saat değil
        return await super().extract_intent(query.split(" GECIKME-")[0], schema)


@pytest.mark.tc("TC-N-07")
@pytest.mark.req("NFR-07", "FR-14")
def test_real_delays_of_50_59_and_61_seconds_notify_within_60_seconds(app, seeded, seeded_session):
    app.state.llm = DelayByQuery(app.state.clock)
    assert app.state.config.ai_total_timeout_s <= 55.0  # bütçe 60 sn mutlak sınırın altında
    clients = {delay: seeded_session("CUSTOMER", 2) for delay in (50, 59, 61)}
    tokens = {d: TOKEN.search(c.get("/ai-search").text).group(1) for d, c in clients.items()}
    manual_client = seeded_session("CUSTOMER", 3)
    results: dict[int, dict[str, Any]] = {}

    def ask(delay: int) -> None:
        started = time.monotonic()
        response = clients[delay].post(
            "/ai-search",
            data={
                "csrf_token": tokens[delay],
                "q": f"32 GB RAM yapmak istiyorum GECIKME-{delay}",
                "device": "DEV-01",
            },
        )
        results[delay] = {
            "elapsed": time.monotonic() - started,
            "status": response.status_code,
            "html": response.text,
        }

    threads = [threading.Thread(target=ask, args=(d,)) for d in (50, 59, 61)]
    began = time.monotonic()
    for thread in threads:
        thread.start()
    time.sleep(2)  # AI istekleri beklerken manuel arama açık mı? (3) adım
    manual_started = time.monotonic()
    manual = manual_client.get("/search?device=DEV-01&category=RAM&target_gb=32&mode=add")
    manual_elapsed = time.monotonic() - manual_started
    for thread in threads:
        thread.join(timeout=LIMIT_S + 30)
    total = time.monotonic() - began

    assert all(not t.is_alive() for t in threads), "AI isteği 90 sn içinde bile dönmedi"
    summary = {d: round(r["elapsed"], 1) for d, r in sorted(results.items())}
    print(f"\nTC-N-07 süreler (sn): {summary}; toplam {total:.1f}; manuel {manual_elapsed:.2f}")
    # 59 ve 61 sn gecikme: kullanıcı en geç 60 sn'de zaman aşımı mesajını görür
    for delay in (59, 61):
        got = results[delay]
        assert got["status"] == 200
        assert got["elapsed"] <= LIMIT_S, f"{delay} sn gecikmede bildirim {got['elapsed']:.1f} sn"
        assert got["elapsed"] >= 5, "bekleme gerçekleşmedi: ölçüm anlamsız"
        assert 'class="notice notice-error"' in got["html"]
        assert "AI" in got["html"] and 'href="/search"' in got["html"]
        assert "Uygun ürünler" not in got["html"]
    # bütçenin altındaki gecikme (50 sn) erken kesilmez: sonuç gelir
    assert results[50]["status"] == 200 and results[50]["elapsed"] >= 49
    assert "notice-error" not in results[50]["html"]
    # AI beklerken manuel arama açık ve hızlı
    assert manual.status_code == 200 and re.search(r"PRD-\d+", manual.text)
    assert manual_elapsed < 5
