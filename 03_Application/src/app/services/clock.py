"""Saat tek yerden okunur; testler `now` fonksiyonunu değiştirebilir."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("Europe/Istanbul")


def now() -> datetime:
    return datetime.now(UTC)


def now_iso() -> str:
    return now().isoformat(timespec="seconds")


def today() -> date:
    return now().date()


def format_local(value: str | None) -> str:
    """Saklanan UTC ISO zamanını ekran için Europe/Istanbul `GG.AA.YYYY SS:DD` yapar (DEF-02)."""
    if not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return value  # çözülemeyen değer ekranı bozmasın
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)  # kayıtlar UTC saklanır
    return parsed.astimezone(DISPLAY_TZ).strftime("%d.%m.%Y %H:%M")
