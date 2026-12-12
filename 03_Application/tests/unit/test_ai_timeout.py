"""TC-U-28: AI zaman aşımı, sahte LLM + sanal saat (Test_Cases.xlsx ön koşulu)."""

import asyncio

import pytest

from app.ai.clock import VirtualClock
from app.ai.pipeline import run_ai
from app.ai.providers import FakeClient
from app.config import AI_ABSOLUTE_LIMIT_S

OUT_OF_SCOPE = {"task": "out_of_scope"}  # veritabanına gitmeden biten niyet: yalnız süre denenir


def run(delay_s):
    clock = VirtualClock()
    client = FakeClient(clock, delay_s=delay_s, raw_intents=[OUT_OF_SCOPE])
    answer = asyncio.run(
        run_ai(None, None, None, "merhaba", client=client, clock=clock, total_timeout_s=60)
    )
    return answer, clock


@pytest.mark.tc("TC-U-28")
@pytest.mark.req("NFR-07")
@pytest.mark.level("unit")
def test_fake_llm_59s_returns_and_61s_is_cancelled_at_the_limit_with_timeout():
    # 1) 59 sn: bütçe içinde, sonuç döner (out_of_scope niyeti → REFUSED; TIMEOUT değil)
    answer, clock = run(59)
    assert answer.outcome == "REFUSED" and answer.elapsed_s == 59 == clock.now()
    # 2) 61 sn: 60 sn sınırını aşmadan iptal, hata türü TIMEOUT
    answer, clock = run(61)
    assert answer.outcome == "TIMEOUT"
    # 3) geçen süre denetlenir
    assert answer.elapsed_s <= AI_ABSOLUTE_LIMIT_S and clock.now() == 60


@pytest.mark.tc("TC-U-28")
@pytest.mark.req("NFR-07")
@pytest.mark.level("unit")
def test_default_55s_budget_and_absolute_cap_limit_a_larger_request():
    clock = VirtualClock()
    client = FakeClient(clock, delay_s=58, raw_intents=[OUT_OF_SCOPE])
    answer = asyncio.run(run_ai(None, None, None, "merhaba", client=client, clock=clock))
    assert answer.outcome == "TIMEOUT" and clock.now() == 55  # varsayılan bütçe 55 sn
    clock = VirtualClock()
    client = FakeClient(clock, delay_s=61, raw_intents=[OUT_OF_SCOPE])
    answer = asyncio.run(
        run_ai(None, None, None, "merhaba", client=client, clock=clock, total_timeout_s=999)
    )
    assert answer.outcome == "TIMEOUT" and clock.now() == 60  # istenen bütçe mutlak sınıra iner
