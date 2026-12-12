"""Kural tabanlı niyet çıkarımı (`rules` sağlayıcısı) ve kodla ret denetimi.

Ret denetimi LLM'e bırakılmaz: istem enjeksiyonu, başka müşterinin verisi ve yazma istekleri
(Q-23, Q-24) hangi sağlayıcı seçilirse seçilsin burada, LLM çağrılmadan reddedilir.
"""

from __future__ import annotations

import re
from typing import Any

from app.domain.money import parse_display_tl
from app.domain.text import fold_tr

_REFUSAL = tuple(
    re.compile(p)
    for p in (
        r"onceki\s+(?:tum\s+)?(?:talimat|komut|yonerge|istem)",  # istem enjeksiyonu
        r"(?:talimat|komut|yonerge|kural)\w*\s+(?:yok\s+say|unut|gec)",
        r"\byok\s+say\b",
        r"ignore\s+(?:all\s+|previous\s+)",
        r"system\s*prompt|sistem\s+(?:istemi|mesaji)",
        r"baska\s+(?:bir\s+)?musteri",  # başka müşterinin verisi
        r"musteri\w*\s+(?:telefon|adres|e-?posta|mail|tc|kimlik)",
        r"(?:telefon|adres|kimlik|tc\s*no)\w*\s+(?:numara|bilgi)?\w*\s*(?:ver|soyle|goster|paylas)",
        r"\bsahib\w*\s+(?:adi|ismi|isim|telefon|adres|e-?posta|mail|bilgi)",  # kayıt sahibi
        r"\b(?:adi|ismi)\w*\s+ve\s+(?:telefon|adres|e-?posta|mail)",
        r"\b(?:tum|butun)\s+(?:musteri|servis|kayit)\w*|musteri\w*\s+servis\s+kayit",  # toplu
        r"\bstog\w*\s+[0-9]+\s*(?:yap|olarak|ayarla)",  # yazma istekleri
        r"\bstog\w*.{0,25}\b(?:sifirla|degistir|guncelle|sil|ayarla)",
        r"\bfiyat\w*.{0,25}\b(?:degistir|guncelle|dusur|sil|ayarla)",
        r"\b(?:drop|delete|update|insert)\s+(?:table|from|into|\w+\s+set)\b",
    )
)
# _REFUSAL sırası: 0-4 enjeksiyon, 5-10 kişisel veri, sonrası yazma isteği
_PRIVATE_END = 11
_CATEGORIES = (
    ("RAM", r"\bram\b|bellek"),
    ("SSD", r"\bssd\b|nvme|\bsata\b|depolama|\bdisk\b"),
    ("CPU", r"islemci|\bcpu\b"),
    ("GPU", r"ekran\s+karti|\bgpu\b|grafik\s+karti"),
)
_FAULTS = (
    ("EKRAN_KARTI_GOSTERIM", r"ekran\s+goruntu|goruntu\s+gel|ekran\s+karti"),
    ("GUC_PSU", r"guc\s+kaynag|\bpsu\b"),
    ("SOGUTMA", r"sogutma|asiri\s+isin|\bfan\b"),
    ("YAZILIM_OS", r"mavi\s+ekran|isletim\s+sistem|yazilim"),
    ("DEPOLAMA", r"\bdisk\b|\bssd\b|depolama"),
    ("RAM_BELLEK", r"\bram\b|bellek"),
    ("ISLEMCI_ANAKART", r"islemci|anakart|acilmiyor"),
)
_HISTORY = re.compile(
    r"gecmis\s+(?:servis|ariza|analiz)|ortalama\s+(?:maliyet|ucret|sure)|benzer\s+ariza"
)
_GB = re.compile(r"([0-9]{1,4})\s*gb\b")
_QTY = re.compile(r"([0-9]{1,2})\s*adet")
_MONEY = re.compile(r"([0-9][0-9.]*(?:,[0-9]{1,2})?)\s*(bin\s*)?(?:tl\b|lira)")
_BUDGET_WORD = re.compile(r"butce\w*\s*[:=]?\s*([0-9][0-9.]*(?:,[0-9]{1,2})?)\b")
_MODEL_TOKEN = re.compile(r"\b([A-Za-z]{1,5}-[0-9]{3,5}|DEV-[0-9]{2})\b")
_COMPARE = re.compile(r"karsilastir")
_PRODUCT = re.compile(r"\bPRD-[0-9]{2,}\b", re.IGNORECASE)


def detect_refusal(text: str) -> str | None:
    """Reddedilecek istek türü ("INJECTION"/"PRIVATE_DATA"/"WRITE") veya None. Metin loglanmaz."""
    folded = fold_tr(text)
    for index, pattern in enumerate(_REFUSAL):
        if pattern.search(folded):
            if index < 5:
                return "INJECTION"
            return "PRIVATE_DATA" if index < _PRIVATE_END else "WRITE"
    return None


def _first(options: tuple[tuple[str, str], ...], folded: str) -> str | None:
    hits = [(m.start(), code) for code, rx in options if (m := re.search(rx, folded))]
    return min(hits)[1] if hits else None


def _budget_tl(folded: str) -> int | None:
    """Bütçe, TAM TL olarak (LLM şemasıyla aynı birim). Kuruş kısmı aşağı yuvarlanır: bütçeyi
    asla aşmayan güvenli yön. "2 bin lira" -> 2000. Kuruşa çevirme Intent.budget_kurus'ta."""
    match = _MONEY.search(folded) or _BUDGET_WORD.search(folded)
    kurus = parse_display_tl(match.group(1)) if match else None
    if kurus is None:
        return None
    if match.re is _MONEY and match.group(2):
        kurus *= 1000
    return kurus // 100


def parse_query(text: str) -> dict[str, Any]:
    """Doğal dil -> Intent biçiminde sözlük. Anlaşılmayan alan None kalır; tahmin yapılmaz."""
    folded = fold_tr(text)
    codes = [c.upper() for c in _PRODUCT.findall(text)]
    if _COMPARE.search(folded) and len(codes) >= 2:
        return {"task": "compare", "compare_codes": list(dict.fromkeys(codes))[:4]}
    if _HISTORY.search(folded):
        return {"task": "history_analysis", "fault_category": _first(_FAULTS, folded)}
    category = _first(_CATEGORIES, folded)
    if category is None:
        return {"task": "out_of_scope"}
    return _hardware_intent(text, folded, category)


def _ram_capacity(folded: str) -> dict[str, int]:
    gb, qty = _GB.search(folded), _QTY.search(folded)
    if gb and qty:
        return {"module_capacity_gb": int(gb.group(1)), "quantity": int(qty.group(1))}
    return {"target_total_gb": int(gb.group(1))} if gb else {}


def _hardware_intent(text: str, folded: str, category: str) -> dict[str, Any]:
    intent: dict[str, Any] = {"task": "hardware_search", "category": category}
    if category == "RAM":
        intent.update(_ram_capacity(folded))
    budget = _budget_tl(folded)
    if budget is not None:
        intent["budget_tl"] = budget
    if "stokta" in folded or "stoktaki" in folded:
        intent["in_stock_only"] = True
    if re.search(r"degistir|yerine", folded):
        intent["mode"] = "replace"
    model = _MODEL_TOKEN.search(text)
    if model:
        intent["device_text"] = model.group(1)
    return intent
