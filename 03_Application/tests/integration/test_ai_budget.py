"""Bütçe birimi: LLM TL (tam sayı) verir, kuruşa çevirme KODLA yapılır (para kuralı)."""

import json

import pytest

from app.ai.intent import INTENT_SCHEMA, parse_intent
from app.ai.providers import FakeClient, FallbackClient, GroqClient
from app.ai.rules import parse_query

DEV = "DEV-01"


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-10", "FR-12", "BR-13")
@pytest.mark.level("integration")
@pytest.mark.parametrize(
    ("text", "tl", "kurus"),
    [
        ("32 GB RAM için bütçem 2000 TL", 2000, 200_000),
        ("1.500 TL bütçeyle 32 GB RAM", 1500, 150_000),
        ("yaklaşık 2 bin lira 32 GB RAM", 2000, 200_000),
        ("2,5 bin TL'ye 32 GB RAM", 2500, 250_000),
        ("Tam 5.000,50 TL'lik bütçeyle RAM", 5000, 500_000),  # kuruş aşağı: bütçeyi aşmaz
        ("2000 lira 32 GB RAM", 2000, 200_000),
    ],
)
def test_rules_budget_is_whole_tl_and_converted_to_kurus_by_code(text, tl, kurus):
    intent = parse_intent(parse_query(text))
    assert intent.budget_tl == tl and intent.budget_kurus == kurus


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-10", "FR-12", "BR-13")
@pytest.mark.level("integration")
def test_llm_and_rules_give_the_same_budget_and_search_result(ai):
    """LLM '2000 TL' için budget_tl=2000 döner (kuruş değil) -> 200000 kuruşluk bütçe uygulanır."""
    query = "32 GB RAM yapmak istiyorum, bütçem 4200 TL"
    llm = FakeClient(
        ai.clock,
        raw_intents=[
            {"task": "hardware_search", "category": "RAM", "target_total_gb": 32, "budget_tl": 4200}
        ],
    )
    via_llm = ai.ask("TECHNICIAN", query, device=DEV, client=llm)
    from app.ai.providers import RulesClient

    via_rules = ai.ask("TECHNICIAN", query, device=DEV, client=RulesClient())
    assert via_llm.intent.budget_kurus == via_rules.intent.budget_kurus == 420_000
    codes = lambda a: {r.item.code for r in a.search.listed}  # noqa: E731
    assert codes(via_llm) == codes(via_rules) and "PRD-05" in codes(via_llm)  # 4.200,00 TL sınırda
    # bir TL eksik: aynı ürün artık listelenmez (birim doğru uygulanıyor)
    tight = FakeClient(
        ai.clock,
        raw_intents=[
            {"task": "hardware_search", "category": "RAM", "target_total_gb": 32, "budget_tl": 4199}
        ],
    )
    assert "PRD-05" not in {
        r.item.code for r in ai.ask("TECHNICIAN", query, device=DEV, client=tight).search.listed
    }


@pytest.mark.tc("TC-I-05")
@pytest.mark.req("FR-10", "BR-13")
@pytest.mark.level("integration")
def test_old_kurus_field_from_llm_is_rejected_and_falls_back_to_correct_rules_budget(ai):
    """Eski birim alanı (budget_kurus: 2000) şemada yok: reddedilir, rules doğru bütçeyi çıkarır."""
    bad = {
        "task": "hardware_search",
        "category": "RAM",
        "target_total_gb": 32,
        "budget_kurus": 2000,
    }

    def transport(url, headers, body, timeout_s):
        return {"choices": [{"message": {"content": json.dumps(bad)}}]}

    client = FallbackClient(GroqClient("SENTETIK-TEST-ANAHTARI", "m", transport=transport))
    answer = ai.ask("TECHNICIAN", "bütçem 2000 TL 32 GB RAM", device=DEV, client=client)
    assert answer.fell_back and answer.intent.budget_kurus == 200_000  # 20 TL değil


@pytest.mark.supporting("niyet şeması bütçe birimini LLM'e açıkça söyler (description)")
def test_schema_tells_llm_the_unit_is_whole_tl_not_kurus():
    field = INTENT_SCHEMA["properties"]["budget_tl"]
    assert "budget_kurus" not in INTENT_SCHEMA["properties"]
    assert "TAM SAYI" in field["description"] and "kuruş DEĞİL" in field["description"]
    from app.ai.providers import strict_schema

    assert "TAM SAYI" in strict_schema(INTENT_SCHEMA)["properties"]["budget_tl"]["description"]
