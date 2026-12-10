"""Ortam değişkenlerinden okunan uygulama ayarları."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    app_env: str
    secret_key: str
    database_url: str
    cookie_secure: bool = False
    session_max_age_s: int = 8 * 60 * 60

    @classmethod
    def from_env(cls, require_secret: bool = True) -> Config:
        """`.env` içeriği ortam değişkeni olarak verilir (uvicorn --env-file).

        SECRET_KEY için varsayılan değer yoktur: eksikse uygulama başlamaz.
        Komut satırı aracı oturum açmadığı için SECRET_KEY'i zorunlu tutmaz.
        """
        secret = os.environ.get("SECRET_KEY", "")
        if require_secret and not secret:
            raise RuntimeError("SECRET_KEY ortam değişkeni tanımlı olmalı (bkz. .env.example).")
        return cls(
            app_env=os.environ.get("APP_ENV", "dev"),
            secret_key=secret,
            database_url=os.environ.get("DATABASE_URL", "sqlite:///./app.db"),
            cookie_secure=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
            session_max_age_s=int(os.environ.get("SESSION_MAX_AGE_S", 8 * 60 * 60)),
        )
