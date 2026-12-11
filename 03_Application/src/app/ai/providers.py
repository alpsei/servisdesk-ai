"""LLM sağlayıcıları (ADR-06): `fake`, `rules`, `ollama`, `api`. Config ile seçilir.

LLM yalnız (1) kısıtlı JSON niyet çıkarır, (2) kodun doğruladığı sonucu açıklar. `explain`
None dönerse hat şablon açıklamaya düşer. Hiçbir sağlayıcı veritabanına erişemez.
"""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.request
from typing import Any, Protocol

from app.ai.clock import Clock
from app.ai.intent import INTENT_SCHEMA
from app.ai.rules import parse_query
from app.config import Config


class LLMUnavailable(RuntimeError):
    """Sağlayıcıya ulaşılamadı veya yapılandırılmadı."""


class LLMClient(Protocol):
    name: str
    is_ai: bool  # False: `rules` (AI'sız mod)

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any: ...

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None: ...


class RulesClient:  # pylint: disable=unused-argument
    """AI'sız mod: regex/anahtar kelime ile aynı niyet JSON'u; açıklama şablondur (UAT)."""

    name, is_ai = "rules", False

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        return parse_query(query)

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:
        return None


class FakeClient:  # pylint: disable=unused-argument,too-many-instance-attributes
    """Deterministik test sağlayıcısı. Aldığı her yük `calls`a yazılır (TC-I-06 denetimi).

    `raw_intents`: sırayla döndürülecek ham niyetler (bozuk JSON denemesi için); verilmezse
    niyet kural ayrıştırıcıdan gelir. `delay_s` sanal/gerçek saat üzerinden beklenir.
    """

    name, is_ai = "fake", True

    def __init__(
        self,
        clock: Clock,
        *,
        raw_intents: list[Any] | None = None,
        explanation: str | None = None,
        delay_s: float = 0.0,
        fail: Exception | None = None,
        explain_fail: Exception | None = None,
        explain_delay_s: float = 0.0,
    ) -> None:
        self.clock, self.raw_intents, self.explanation = clock, list(raw_intents or []), explanation
        self.delay_s, self.fail = delay_s, fail
        self.explain_fail, self.explain_delay_s = explain_fail, explain_delay_s
        self.calls: list[dict[str, Any]] = []

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        self.calls.append({"step": "intent", "query": query})
        await self.clock.sleep(self.delay_s)
        if self.fail:
            raise self.fail
        return self.raw_intents.pop(0) if self.raw_intents else parse_query(query)

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:
        self.calls.append({"step": "explain", "verified": verified, "mode": mode})
        await self.clock.sleep(self.explain_delay_s)
        if self.explain_fail:
            raise self.explain_fail
        return self.explanation


class OllamaClient:
    """Yerel Ollama istemcisi (yalnız istemci kodu; model seçimi ADR-06 ölçümünü bekliyor)."""

    name, is_ai = "ollama", True

    def __init__(self, url: str, model: str, timeout_s: float = 50.0) -> None:
        self.url, self.model, self.timeout_s = url.rstrip("/"), model, timeout_s

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not self.model:
            raise LLMUnavailable("Ollama modeli yapılandırılmadı (OLLAMA_MODEL).")
        request = urllib.request.Request(  # noqa: S310  (şema sabit: http yerel adres)
            f"{self.url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:  # noqa: S310  # nosec B310
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise LLMUnavailable("Ollama'ya ulaşılamadı.") from exc

    async def _chat(self, system: str, user: str, schema: dict[str, Any] | None) -> str:
        body: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "options": {"temperature": 0, "seed": 7},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if schema is not None:
            body["format"] = schema
        data = await asyncio.to_thread(self._post, body)
        return str(data.get("message", {}).get("content", ""))

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        system = (
            "Kullanıcının donanım isteğinden yalnız verilen şemaya uyan JSON üret. "
            "Ürün, fiyat veya stok uydurma; bilmediğin alanı null bırak."
        )
        return await self._chat(system, query, schema)

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:  # pylint: disable=unused-argument
        system = (
            "Aşağıdaki doğrulanmış sonucu Türkçe, kısa ve yalnız bu verideki kimlik ve "
            "rakamlarla açıkla. Yeni ürün, fiyat, stok veya sayı ekleme."
        )
        return await self._chat(system, json.dumps(verified, ensure_ascii=False), None)


class ApiClient:  # pylint: disable=unused-argument
    """Harici API iskeleti. Anahtar .env'den gelir (repoya girmez); henüz çağrı uygulanmadı."""

    name, is_ai = "api", True

    def __init__(self, url: str, key: str) -> None:
        self.url, self._key = url, key

    def __repr__(self) -> str:  # anahtar asla yazdırılmaz
        return f"ApiClient(url={self.url!r}, key={'set' if self._key else 'unset'})"

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        raise LLMUnavailable("api sağlayıcısı henüz uygulanmadı veya yapılandırılmadı.")

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:
        raise LLMUnavailable("api sağlayıcısı henüz uygulanmadı veya yapılandırılmadı.")


def build_client(config: Config, clock: Clock) -> LLMClient:
    """Config.llm_provider'a göre sağlayıcı. Varsayılan: `rules` (AI'sız)."""
    match config.llm_provider:
        case "fake":
            return FakeClient(clock)
        case "ollama":
            return OllamaClient(
                config.ollama_url, config.ollama_model, config.ai_total_timeout_s - 5
            )
        case "api":
            return ApiClient(config.api_url, config.api_key)
        case _:
            return RulesClient()


__all__ = ["INTENT_SCHEMA", "LLMClient", "build_client", "LLMUnavailable"]
