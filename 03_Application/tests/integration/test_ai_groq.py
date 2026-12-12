"""Groq sağlayıcısı: gerçek ağ çağrısı YOK; HTTP katmanı sahte transport ile değiştirilir.

Hata durumlarında (429/5xx/ağ/zaman aşımı/bozuk JSON/anahtar yok) hat otomatik `rules`a düşer,
ekranda not görünür; anahtar hiçbir çıktıda (yanıt, log, denetim, hata) bulunmaz.
"""

import asyncio
import io
import json
import logging

import pytest

from app.ai.providers import (
    GROQ_URL,
    FallbackClient,
    GroqClient,
    LLMUnavailable,
    build_client,
)
from app.config import Config

KEY = "SENTETIK-TEST-ANAHTARI-0123456789"  # sentetik; gerçek anahtar değildir
DEV = "DEV-01"
INTENT = {"task": "hardware_search", "category": "RAM", "target_total_gb": 32, "mode": "add"}
ok_body = lambda content: {"choices": [{"message": {"content": content}}]}  # noqa: E731


class FakeTransport:
    """Sırayla yanıt/istisna verir; her çağrıyı (url, başlık, gövde) kaydeder."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def __call__(self, url, headers, body, timeout_s):
        self.calls.append(
            {"url": url, "headers": dict(headers), "body": body, "timeout": timeout_s}
        )
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def groq(transport, key=KEY):
    return FallbackClient(GroqClient(key, "test-model", transport=transport))


def ask(ai, client, query="32 GB RAM yapmak istiyorum", **kw):
    return ai.ask("TECHNICIAN", query, device=DEV, client=client, **kw)


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-10", "FR-11", "FR-12")
@pytest.mark.level("integration")
def test_groq_success_uses_json_mode_and_keeps_decision_in_code(ai):
    transport = FakeTransport(ok_body(json.dumps(INTENT)))
    answer = ask(ai, groq(transport))
    assert answer.outcome == "OK" and answer.provider == "groq" and not answer.fell_back
    assert answer.search.listed  # sonuç planner'dan (kod), LLM'den değil
    first = transport.calls[0]
    assert first["url"] == GROQ_URL and first["body"]["model"] == "test-model"
    fmt = first["body"]["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["strict"] is True
    schema = fmt["json_schema"]["schema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])  # strict: hepsi zorunlu
    assert "default" not in json.dumps(schema) and "minimum" not in json.dumps(schema)
    assert first["headers"]["Authorization"] == f"Bearer {KEY}"
    assert first["timeout"] <= 20


@pytest.mark.tc("TC-I-08")
@pytest.mark.req("FR-16", "NFR-05", "NFR-07")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    "failure",
    [
        LLMUnavailable("HTTP 429", reason="http_429"),
        LLMUnavailable("HTTP 503", reason="http_503"),
        LLMUnavailable("ağ hatası", reason="network"),
        LLMUnavailable("zaman aşımı", reason="timeout"),
        ok_body("bu JSON değil"),
        ok_body('{"task": "uydurma"}'),
        {"beklenmeyen": "biçim"},
    ],
    ids=["429", "503", "network", "timeout", "bad_json", "bad_schema", "bad_shape"],
)
def test_groq_failures_fall_back_to_rules_with_screen_note(ai, failure):
    transport = FakeTransport(failure)
    answer = ask(ai, groq(transport))
    assert answer.fell_back and answer.provider == "groq->rules" and not answer.is_ai
    assert answer.outcome == "OK" and answer.search.listed  # kural tabanlı sonuç yine gelir
    assert answer.explanation_source == "template"
    # bozuk JSON'da tek yeniden deneme; ağ/429/5xx'te yeniden deneme yok
    assert len(transport.calls) == (2 if isinstance(failure, dict) and "choices" in failure else 1)


@pytest.mark.supporting("Groq: ilk yanıt bozuk, ikinci deneme geçerli; yedeğe düşmez")
def test_groq_bad_json_then_valid_retry_does_not_fall_back(ai):
    transport = FakeTransport(
        ok_body("{bozuk"), ok_body(json.dumps(INTENT)), ok_body("PRD-01 var.")
    )
    answer = ask(ai, groq(transport))
    assert (
        not answer.fell_back and answer.provider == "groq" and len(transport.calls) == 3
    )  # 2 niyet + 1 açıklama


@pytest.mark.supporting("Groq: açıklama çağrısı hata verirse şablona düşer ve not gösterilir")
def test_groq_explain_failure_falls_back_to_template(ai):
    transport = FakeTransport(
        ok_body(json.dumps(INTENT)), LLMUnavailable("HTTP 429", reason="http_429")
    )
    answer = ask(ai, groq(transport))
    assert answer.fell_back and answer.explanation_source == "template" and answer.search.listed


@pytest.mark.tc("TC-I-08")
@pytest.mark.req("FR-16", "NFR-05")
@pytest.mark.level("integration")
def test_missing_key_falls_back_to_rules_without_any_network_call(ai):
    transport = FakeTransport(ok_body(json.dumps(INTENT)))
    answer = ask(ai, groq(transport, key=""))
    assert answer.fell_back and answer.search.listed and transport.calls == []


@pytest.mark.tc("TC-I-06")
@pytest.mark.req("FR-16", "BR-15")
@pytest.mark.level("integration")
def test_groq_payload_and_audit_contain_no_personal_data(ai):
    user = ai.user("CUSTOMER", 2)
    query = f"Ben {user.full_name}, 0532 123 45 67, ali@example.com. Bu cihaza 32 GB RAM arıyorum"
    transport = FakeTransport(ok_body(json.dumps(INTENT)), ok_body("PRD-01 var."))
    ai.ask("CUSTOMER", query, device=DEV, client=groq(transport), index=2, names=(user.full_name,))
    wire = json.dumps([c["body"] for c in transport.calls], ensure_ascii=False, default=str)
    for secret in (user.full_name, user.email, "0532", "ali@example.com"):
        assert secret not in wire, secret
    assert "[" in wire  # maskeli yer tutucu gitti: ham metin değil
    for row in ai.audit_rows():
        stored = f"{row.query_redacted} {row.intent_json} {row.cited_ids} {row.model}"
        for secret in (user.full_name, user.email, "0532", "ali@example.com", KEY):
            assert secret not in stored


@pytest.mark.supporting("Groq: anahtar yanıt, denetim, log ve hata mesajında asla görünmez")
@pytest.mark.parametrize(
    "failure",
    [LLMUnavailable("HTTP 429", reason="http_429"), RuntimeError(f"içinde {KEY} geçen hata")],
)
def test_api_key_never_appears_in_answer_logs_audit_or_repr(ai, caplog, failure):
    transport = FakeTransport(failure)
    client = groq(transport)
    with caplog.at_level(logging.DEBUG):
        answer = ask(ai, client)
    seen = [
        repr(answer),
        caplog.text,
        repr(client),
        repr(client.primary),
        repr(Config("t", "x", "sqlite://", groq_api_key=KEY)),
    ]
    seen += [f"{r.query_redacted} {r.model} {r.intent_json}" for r in ai.audit_rows()]
    for text in seen:
        assert KEY not in text
    assert "ai.fallback" in caplog.text and "reason=" in caplog.text  # düşme olayı loglandı


@pytest.mark.supporting("Groq: gerçek HTTP katmanı hata metnine anahtar sızdırmaz")
def test_default_transport_maps_errors_without_leaking_headers(monkeypatch):
    import urllib.error

    from app.ai import providers

    def boom(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "Too Many", {}, None)

    monkeypatch.setattr(providers.urllib.request, "urlopen", boom)
    client = GroqClient(KEY, "m")
    with pytest.raises(LLMUnavailable) as caught:
        asyncio.run(client.extract_intent("x", {}))
    assert caught.value.reason == "http_429" and KEY not in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.supporting("Groq: sağlayıcı seçimi ve varsayılanlar (rules kalır)")
def test_provider_selection_defaults_and_env(monkeypatch):
    from app.ai.clock import VirtualClock
    from app.ai.providers import RulesClient

    base = {"app_env": "t", "secret_key": "x", "database_url": "sqlite://"}
    assert isinstance(build_client(Config(**base), VirtualClock()), RulesClient)  # varsayılan
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", f"  {KEY}  ")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    config = Config.from_env(require_secret=False)
    assert config.groq_api_key == KEY and config.groq_model == "openai/gpt-oss-20b"
    monkeypatch.setenv("GROQ_MODEL", "baska-model")
    assert Config.from_env(require_secret=False).groq_model == "baska-model"


@pytest.mark.supporting("Groq: şema modu reddedilirse (HTTP 400) json_object'e iner ve hatırlar")
def test_groq_schema_mode_unsupported_falls_back_to_json_object_and_remembers(ai):
    transport = FakeTransport(
        LLMUnavailable("HTTP 400", reason="http_400"),
        ok_body(json.dumps(INTENT)),
        ok_body("PRD-01 var."),
        ok_body(json.dumps(INTENT)),
        ok_body("PRD-01 var."),
    )
    client = groq(transport)
    first = ask(ai, client)
    assert not first.fell_back and first.provider == "groq"  # yedeğe (rules) DÜŞMEDİ
    formats = [c["body"].get("response_format", {}).get("type") for c in transport.calls]
    assert formats[:2] == ["json_schema", "json_object"]
    ask(ai, client)  # ikinci istek doğrudan json_object ile gider
    assert transport.calls[3]["body"]["response_format"] == {"type": "json_object"}


@pytest.mark.supporting("Groq: strict şema üretici (tüm alanlar zorunlu, sınır anahtarları atılır)")
def test_strict_schema_helper_is_pure_and_keeps_enums_and_nullability():
    from app.ai.intent import INTENT_SCHEMA
    from app.ai.providers import strict_schema

    before = json.dumps(INTENT_SCHEMA, sort_keys=True)
    out = strict_schema(INTENT_SCHEMA)
    assert json.dumps(INTENT_SCHEMA, sort_keys=True) == before  # girdi değişmedi
    assert out["properties"]["task"]["enum"] == INTENT_SCHEMA["properties"]["task"]["enum"]
    assert {"type": "null"} in out["properties"]["category"]["anyOf"]
    assert "pattern" not in json.dumps(out) and "maxItems" not in json.dumps(out)


class _Resp:
    def __init__(self, body: bytes):
        self.body = body

    def read(self, *_):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.mark.tc("TC-I-08")
@pytest.mark.req("FR-16", "NFR-05")
@pytest.mark.level("integration")
def test_real_transport_sends_explicit_user_agent_and_never_python_default(monkeypatch):
    from app.ai import providers

    seen = {}

    def fake_urlopen(request, timeout):
        seen.update({k.lower(): v for k, v in request.header_items()})
        return _Resp(json.dumps(ok_body(json.dumps(INTENT))).encode())

    monkeypatch.setattr(providers.urllib.request, "urlopen", fake_urlopen)
    asyncio.run(GroqClient(KEY, "m").extract_intent("x", {}))
    assert seen["user-agent"] == providers.USER_AGENT
    assert seen["user-agent"].startswith("servisdesk-ai/1.0") and "Python-urllib" not in str(seen)


@pytest.mark.tc("TC-I-08")
@pytest.mark.req("FR-16", "NFR-05")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b"<!DOCTYPE html><html><title>Attention Required</title></html>", "cloudflare_block"),
        (
            b'{"error": {"message": "Access denied", "code": "forbidden"}}',
            "forbidden Access denied",
        ),
        (b"duz metin " + b"x" * 500, "duz metin"),
        (f'{{"error": {{"message": "anahtar {KEY} gecersiz"}}}}'.encode(), "[gizli]"),
    ],
    ids=["html", "json", "plain_truncated", "key_masked"],
)
def test_403_body_summary_is_safe_and_key_free(monkeypatch, caplog, body, expected):
    import urllib.error

    from app.ai import providers

    def deny(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(body))

    monkeypatch.setattr(providers.urllib.request, "urlopen", deny)
    with pytest.raises(LLMUnavailable) as caught:
        asyncio.run(GroqClient(KEY, "m").extract_intent("x", {}))
    err = caught.value
    assert err.reason == "http_403" and expected in err.detail and len(err.detail) <= 200
    assert KEY not in err.detail and KEY not in str(err) and "Bearer" not in err.detail
    # yedeğe düşme logunda özet var, anahtar ve Authorization yok
    client = FallbackClient(GroqClient(KEY, "m"))
    with caplog.at_level(logging.DEBUG):
        asyncio.run(client.extract_intent("32 GB RAM", {}))
    assert "reason=http_403" in caplog.text and expected in caplog.text
    assert KEY not in caplog.text and "Authorization" not in caplog.text
