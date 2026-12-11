"""Ortam değişkenlerinden okunan uygulama ayarları."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

LLM_PROVIDERS = ("fake", "rules", "ollama", "groq")
AI_ABSOLUTE_LIMIT_S = 60.0  # NFR-07: kullanıcı en geç 60 sn'de bilgilendirilir


@dataclass(frozen=True)
class Config:  # pylint: disable=too-many-instance-attributes
    app_env: str
    secret_key: str
    database_url: str
    cookie_secure: bool = False
    session_max_age_s: int = 8 * 60 * 60
    # AI katmanı (ARCHITECTURE §6.3, §6.6): varsayılan `rules` = AI'sız, kural tabanlı mod.
    llm_provider: str = "rules"
    ai_total_timeout_s: float = 55.0
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""  # ADR-06 ölçümü bekliyor: model adı seçilmedi
    groq_model: str = "llama-3.3-70b-versatile"
    groq_api_key: str = field(default="", repr=False)  # yalnız ortamdan; repoya/loga/ekrana girmez

    @classmethod
    def from_env(cls, require_secret: bool = True) -> Config:
        """`.env` içeriği ortam değişkeni olarak verilir (uvicorn --env-file).

        SECRET_KEY için varsayılan değer yoktur: eksikse uygulama başlamaz.
        Komut satırı aracı oturum açmadığı için SECRET_KEY'i zorunlu tutmaz.
        """
        secret = os.environ.get("SECRET_KEY", "")
        if require_secret and not secret:
            raise RuntimeError("SECRET_KEY ortam değişkeni tanımlı olmalı (bkz. .env.example).")
        provider = os.environ.get("LLM_PROVIDER", "rules").strip().lower()
        if provider not in LLM_PROVIDERS:
            raise RuntimeError(f"LLM_PROVIDER şunlardan biri olmalı: {', '.join(LLM_PROVIDERS)}.")
        timeout = float(os.environ.get("AI_TOTAL_TIMEOUT_S", "55"))
        if not 1 <= timeout <= AI_ABSOLUTE_LIMIT_S:
            raise RuntimeError(
                f"AI_TOTAL_TIMEOUT_S 1 ile {AI_ABSOLUTE_LIMIT_S:g} sn arasında olmalı."
            )
        return cls(
            app_env=os.environ.get("APP_ENV", "dev"),
            secret_key=secret,
            database_url=os.environ.get("DATABASE_URL", "sqlite:///./app.db"),
            cookie_secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
            session_max_age_s=int(os.environ.get("SESSION_MAX_AGE_S", 8 * 60 * 60)),
            llm_provider=provider,
            ai_total_timeout_s=timeout,
            ollama_url=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
            ollama_model=os.environ.get("OLLAMA_MODEL", ""),
            groq_model=os.environ.get("GROQ_MODEL", "").strip() or "llama-3.3-70b-versatile",
            groq_api_key=os.environ.get("GROQ_API_KEY", "").strip(),
        )
