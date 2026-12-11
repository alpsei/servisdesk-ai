"""Hata enjeksiyonu: testler transaction ortasında istisna fırlatmak için kullanır (FR-20).

Üretimde `injector` None'dır ve `checkpoint` hiçbir şey yapmaz.
"""

from __future__ import annotations

from collections.abc import Callable

injector: Callable[[str], None] | None = None  # pylint: disable=invalid-name


def checkpoint(name: str) -> None:
    if injector is not None:
        injector(name)
