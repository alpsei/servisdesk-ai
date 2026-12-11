"""Niyet şeması (ARCHITECTURE §6.1). LLM çıktısı yalnız bu şemaya uygun JSON olabilir.

Katı doğrulama: bilinmeyen alan, tür uyuşmazlığı ("5" metni, float, bool) ve aralık dışı değer
reddedilir. Ürün/fiyat/stok değeri LLM'den hiç alınmaz; bütçe LLM'den TL cinsinden tam sayı
(`budget_tl`) istenir; kuruşa çevirme `budget_kurus` özelliğinde kodla yapılır.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.domain.faults import FAULT_CATEGORIES
from app.domain.money import tl_to_kurus

Task = Literal["hardware_search", "compare", "history_analysis", "out_of_scope"]
PRODUCT_CODE = r"PRD-[0-9]{2,}"


class IntentError(ValueError):
    """Geçersiz/bozuk niyet: kullanıcıya "anlayamadım" denir; hiçbir değer uydurulmaz."""


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    task: Task
    category: Literal["RAM", "SSD", "CPU", "GPU"] | None = None
    target_total_gb: Annotated[int, Field(ge=1, le=4096)] | None = None
    module_capacity_gb: Annotated[int, Field(ge=1, le=256)] | None = None
    quantity: Annotated[int, Field(ge=1, le=64)] | None = None
    budget_tl: Annotated[int, Field(ge=0, le=10**8)] | None = Field(
        default=None,
        description=(
            "Kullanıcının bütçesi, TÜRK LİRASI cinsinden TAM SAYI (kuruş DEĞİL). "
            "'2000 TL' -> 2000; '1.500 TL' -> 1500; '2 bin lira' -> 2000; belirtilmediyse null."
        ),
    )
    in_stock_only: bool = False
    mode: Literal["add", "replace"] = "add"
    device_text: Annotated[str, Field(max_length=200)] | None = None
    fault_category: str | None = None
    compare_codes: list[Annotated[str, Field(pattern=f"^{PRODUCT_CODE}$")]] = Field(
        default_factory=list, max_length=4
    )

    @property
    def budget_kurus(self) -> int | None:
        """TL -> kuruş çevirisi KODLA yapılır (LLM'e hesap yaptırılmaz; para tamsayı kuruş)."""
        return None if self.budget_tl is None else tl_to_kurus(self.budget_tl)

    @field_validator("fault_category")
    @classmethod
    def _known_fault(cls, value: str | None) -> str | None:
        if value is not None and value not in FAULT_CATEGORIES:
            raise ValueError("bilinmeyen arıza kategorisi")
        return value


INTENT_SCHEMA: dict[str, Any] = Intent.model_json_schema()


def parse_intent(raw: Any) -> Intent:
    """dict veya JSON metni -> Intent. Her türlü bozukluk IntentError olur (iç ayrıntı sızmaz)."""
    try:
        data = json.loads(raw) if isinstance(raw, str | bytes) else raw
        if not isinstance(data, dict):
            raise IntentError("Niyet bir JSON nesnesi olmalı.")
        return Intent.model_validate(data)
    except (ValidationError, json.JSONDecodeError, TypeError, RecursionError) as exc:
        raise IntentError("Niyet JSON'u şemaya uymuyor.") from exc
