"""LLM sağlayıcıları (ADR-06): `fake`, `rules`, `ollama`, `groq`. Config ile seçilir.

LLM yalnız (1) kısıtlı JSON niyet çıkarır, (2) kodun doğruladığı sonucu açıklar. `explain`
None dönerse hat şablon açıklamaya düşer. Hiçbir sağlayıcı veritabanına erişemez.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

from app.ai.clock import Clock
from app.ai.intent import INTENT_SCHEMA, IntentError, parse_intent
from app.ai.rules import parse_query
from app.config import Config

logger = logging.getLogger("app.ai")


class LLMUnavailable(RuntimeError):
    """Sağlayıcıya ulaşılamadı veya yapılandırılmadı. `reason` yalnız kısa bir kod (loglanır)."""

    def __init__(self, message: str, reason: str = "unavailable", detail: str = "") -> None:
        super().__init__(message)
        self.reason = reason
        self.detail = detail  # anahtarsız, kısaltılmış gövde özeti (yalnız HTTP hatalarında)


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


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"  # sabit: anahtar başka adrese gitmez
GROQ_DEFAULT_MODEL = "openai/gpt-oss-20b"
# Python varsayılan User-Agent'ı Cloudflare'de 403 alır; açık UA gönderilir.
USER_AGENT = "servisdesk-ai/1.0 (+https://github.com/alpsei/servisdesk-ai)"
GROQ_CALL_TIMEOUT_S = 20.0  # tek çağrı üst sınırı; iki deneme + yedek toplam bütçeye (55 sn) sığar
_STRICT_DROP = frozenset(
    {"default", "title", "minimum", "maximum", "maxLength", "minLength", "maxItems", "minItems"}
    | {"pattern", "format"}
)


def strict_schema(schema: Any) -> Any:
    """Groq `strict: true` için şema: tüm alanlar zorunlu, ek alan yok, desteklenmeyen sınır
    anahtarları atılır. Sınırları `parse_intent` yine denetler (güven kaynağı o)."""
    if isinstance(schema, list):
        return [strict_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: strict_schema(v) for k, v in schema.items() if k not in _STRICT_DROP}
    props = out.get("properties")
    if isinstance(props, dict):
        out["required"] = list(props)
        out["additionalProperties"] = False
    return out


Transport = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


def _json_error_summary(text: str) -> str:
    """JSON gövdedeki error.code/message (ya da düz error) metni; ayrıştırılamazsa boş."""
    try:
        error = json.loads(text).get("error")
    except (ValueError, AttributeError):
        return ""
    if isinstance(error, dict):
        return " ".join(str(error[k]) for k in ("code", "message") if error.get(k))
    return str(error) if error else ""


def summarize_error_body(raw: bytes | str, secrets: tuple[str, ...] = ()) -> str:
    """HTTP hata gövdesinden güvenli özet: JSON ise error.message/code, HTML ise
    `cloudflare_block`, değilse ilk 200 karakter. Verilen gizli değerler maskelenir."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    text = text.strip()
    if text[:1] in "<" or "<html" in text[:300].lower():
        summary = "cloudflare_block"
    else:
        summary = _json_error_summary(text)
    summary = (summary or text)[:200]
    for secret in filter(None, secrets):
        summary = summary.replace(secret, "[gizli]")
    return " ".join(summary.split())


def _urllib_transport(
    url: str, headers: dict[str, str], body: dict[str, Any], timeout_s: float
) -> dict[str, Any]:
    """Gerçek HTTP çağrısı. Hata metnine istek başlığı (anahtar) asla girmez."""
    request = urllib.request.Request(  # noqa: S310  (şema sabit: https)
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310  # nosec B310
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(2000)
        except (OSError, ValueError):
            body = b""
        token = headers.get("Authorization", "").removeprefix("Bearer ")
        detail = summarize_error_body(body, (token,))
        raise LLMUnavailable(f"HTTP {exc.code}", reason=f"http_{exc.code}", detail=detail) from None
    except TimeoutError:
        raise LLMUnavailable("zaman aşımı", reason="timeout") from None
    except (urllib.error.URLError, OSError):
        raise LLMUnavailable("ağ hatası", reason="network") from None
    except ValueError:
        raise LLMUnavailable("bozuk yanıt", reason="bad_response") from None


class GroqClient:
    """Groq (OpenAI uyumlu chat completions). Anahtar yalnız ortamdan gelir ve yalnız
    `Authorization` başlığında kullanılır; log, hata ve repr'e girmez (ADR-06)."""

    name, is_ai = "groq", True

    def __init__(
        self,
        key: str,
        model: str = GROQ_DEFAULT_MODEL,
        *,
        transport: Transport = _urllib_transport,
        timeout_s: float = GROQ_CALL_TIMEOUT_S,
    ) -> None:
        self._key, self.model = key, model or GROQ_DEFAULT_MODEL
        self._strict = True  # model/uç nokta şemayı reddederse (HTTP 400) json_object'e iner
        self._transport, self.timeout_s = transport, timeout_s

    def __repr__(self) -> str:
        return f"GroqClient(model={self.model!r}, key={'set' if self._key else 'unset'})"

    async def _chat(
        self, system: str, user: str, *, response_format: dict[str, Any] | None = None
    ) -> str:
        if not self._key:
            raise LLMUnavailable("GROQ_API_KEY tanımlı değil.", reason="no_key")
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if response_format is not None:
            body["response_format"] = response_format
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self._key}",
        }
        data = await asyncio.to_thread(self._transport, GROQ_URL, headers, body, self.timeout_s)
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError):
            raise LLMUnavailable("beklenmeyen yanıt biçimi", reason="bad_response") from None

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        system = (
            "Kullanıcının donanım isteğinden yalnız şu JSON şemasına uyan TEK bir JSON nesnesi "
            f"üret: {json.dumps(schema, ensure_ascii=False)} "
            "Ürün, fiyat veya stok uydurma; bilmediğin alanı null bırak. "
            "budget_tl alanı TÜRK LİRASI cinsinden tam sayıdır (kuruş değil): '2000 TL' -> 2000."
        )
        if self._strict:
            strict = {
                "type": "json_schema",
                "json_schema": {"name": "intent", "strict": True, "schema": strict_schema(schema)},
            }
            try:
                return await self._chat(system, query, response_format=strict)
            except LLMUnavailable as exc:
                if exc.reason != "http_400":
                    raise
                self._strict = False  # şema modu desteklenmiyor: json_object'te kal
                logger.warning("ai.groq_schema_mode_unsupported model=%s", self.model)
        return await self._chat(system, query, response_format={"type": "json_object"})

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:  # pylint: disable=unused-argument
        system = (
            "Aşağıdaki doğrulanmış sonucu Türkçe, kısa ve yalnız bu verideki kimlik ve "
            "rakamlarla açıkla. Yeni ürün, fiyat, stok veya sayı ekleme."
        )
        return await self._chat(system, json.dumps(verified, ensure_ascii=False))


class FallbackClient:
    """Birincil sağlayıcı (Groq) başarısız olursa istek içinde `rules`a düşer.

    Düşme nedenleri: anahtar yok, 429/5xx, ağ, zaman aşımı, bozuk JSON (tek yeniden denemeden
    sonra). Yalnız neden kodu loglanır; anahtar, sorgu ve yanıt metni loglanmaz. Durum istek
    başına tutulur: `scoped()` her istek için yeni bir örnek verir.
    """

    def __init__(self, primary: LLMClient, fallback: LLMClient | None = None) -> None:
        self.primary, self.fallback = primary, fallback or RulesClient()
        self.fell_back = False

    def __repr__(self) -> str:
        return f"FallbackClient({self.primary!r})"

    @property
    def name(self) -> str:
        return f"{self.primary.name}->rules" if self.fell_back else self.primary.name

    @property
    def is_ai(self) -> bool:
        return not self.fell_back

    def scoped(self) -> FallbackClient:
        return FallbackClient(self.primary, self.fallback)

    def _fall(self, reason: str, detail: str = "") -> None:
        self.fell_back = True
        extra = f" detail={detail!r}" if detail else ""
        logger.warning("ai.fallback provider=%s reason=%s%s", self.primary.name, reason, extra)

    async def extract_intent(self, query: str, schema: dict[str, Any]) -> Any:
        reason, detail = "bad_json", ""
        if not self.fell_back:
            for _ in range(2):  # bozuk JSON'da tek yeniden deneme (mevcut mantık)
                try:
                    raw = await self.primary.extract_intent(query, schema)
                    parse_intent(raw)
                    return raw
                except IntentError:
                    continue
                except LLMUnavailable as exc:
                    reason, detail = exc.reason, exc.detail
                    break
                except Exception:  # pylint: disable=broad-exception-caught  # sağlayıcı sınırı
                    reason = "error"
                    break
            self._fall(reason, detail)
        return await self.fallback.extract_intent(query, schema)

    async def explain(self, verified: dict[str, Any], mode: str) -> str | None:
        if self.fell_back:
            return None
        try:
            return await self.primary.explain(verified, mode)
        except LLMUnavailable as exc:
            self._fall(exc.reason, exc.detail)
        except Exception:  # pylint: disable=broad-exception-caught  # sağlayıcı sınırı
            self._fall("error")
        return None


def build_client(config: Config, clock: Clock) -> LLMClient:
    """Config.llm_provider'a göre sağlayıcı. Varsayılan: `rules` (AI'sız)."""
    match config.llm_provider:
        case "fake":
            return FakeClient(clock)
        case "ollama":
            return OllamaClient(
                config.ollama_url, config.ollama_model, config.ai_total_timeout_s - 5
            )
        case "groq":
            return FallbackClient(GroqClient(config.groq_api_key, config.groq_model))
        case _:
            return RulesClient()


__all__ = ["INTENT_SCHEMA", "LLMClient", "build_client", "LLMUnavailable"]
