"""Zaman kaynağı: üretimde gerçek saat, testte sanal saat (TC-U-28).

`deadline(bütçe)` süre dolunca `TimeoutError` fırlatır. Gerçek saatte `asyncio.timeout`, sanal
saatte `sleep` çağrısı bütçeyi aşacaksa sınırda iptal eder: test saniyeler beklemez ama
"61 sn'lik LLM 60 sn sınırını aşmadan iptal edilir" davranışı aynen denenir.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Protocol


class Clock(Protocol):
    def now(self) -> float: ...

    async def sleep(self, seconds: float) -> None: ...

    def deadline(self, budget_s: float) -> AbstractAsyncContextManager[None]: ...


class RealClock:
    def now(self) -> float:
        return time.monotonic()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    def deadline(self, budget_s: float) -> AbstractAsyncContextManager[None]:
        return asyncio.timeout(max(budget_s, 0.0))


class VirtualClock:
    """Gerçekte beklemeyen saat: `sleep(n)` sanal zamanı n sn ilerletir."""

    def __init__(self) -> None:
        self.t = 0.0
        self._limit: float | None = None

    def now(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        if self._limit is not None and self.t + seconds > self._limit:
            self.t = self._limit  # iptal sınırda olur, sınırı aşmaz
            raise TimeoutError
        self.t += seconds

    @asynccontextmanager
    async def _deadline(self, budget_s: float) -> AsyncIterator[None]:
        previous, self._limit = self._limit, self.t + max(budget_s, 0.0)
        try:
            yield
        finally:
            self._limit = previous

    def deadline(self, budget_s: float) -> AbstractAsyncContextManager[None]:
        return self._deadline(budget_s)
