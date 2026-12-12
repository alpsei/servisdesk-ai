"""Groq manuel duman testi (CI'da ÇALIŞMAZ; gerçek ağ çağrısı yapar).

Kullanım (03_Application/ içinden):
    CMD:   set GROQ_API_KEY=...   &&   set PYTHONPATH=src   &&   python tools/smoke_groq.py
    bash:  GROQ_API_KEY=... PYTHONPATH=src python tools/smoke_groq.py

Anahtar yalnız ortamdan okunur ve hiçbir yere yazılmaz. Tek örnek sorgu gönderir; niyet
çıkarımının sonucunu ve gecikmeyi yazar. Hata olursa yalnız hata kodunu yazar.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time

from app.ai.intent import INTENT_SCHEMA, IntentError, parse_intent
from app.ai.providers import GroqClient, LLMUnavailable

QUERY = "Dizüstü bilgisayarıma 32 GB RAM yapmak istiyorum, bütçem 2000 TL"


async def main() -> int:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        print("GROQ_API_KEY ortam değişkeni tanımlı değil; çağrı yapılmadı.")
        return 2
    client = GroqClient(key, os.environ.get("GROQ_MODEL", "").strip() or "openai/gpt-oss-20b")
    print(f"Model: {client.model}\nSorgu: {QUERY}")
    started = time.perf_counter()
    try:
        raw = await client.extract_intent(QUERY, INTENT_SCHEMA)
        intent = parse_intent(raw)
    except LLMUnavailable as exc:
        print(f"BAŞARISIZ: {exc.reason} ({time.perf_counter() - started:.2f} sn)")
        if exc.detail:
            print(f"Gövde özeti (anahtarsız): {exc.detail}")
        return 1
    except IntentError:
        print(f"BAŞARISIZ: yanıt şemaya uymadı ({time.perf_counter() - started:.2f} sn)")
        return 1
    print(f"Niyet: {intent.model_dump(exclude_none=True)}")
    if intent.budget_tl is not None:  # TL -> kuruş çevirisi kodla (Intent.budget_kurus)
        print(f"Bütçe: {intent.budget_tl} TL -> {intent.budget_kurus} kuruş (kodla çevrildi)")
    print(f"Gecikme: {time.perf_counter() - started:.2f} sn")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
