"""Otomatik geçiş: önce ana provider denenir, hata verirse yedeğe geçilir.

Ana provider kota hatası (429) verdiyse bir süre ("soğuma") hiç denenmez; her
istekte önce dolu olduğunu bildiğimiz servise gidip zaman kaybetmeyiz.
"""

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from .base import LLMProvider, Message, ProviderError, RateLimitError

logger = logging.getLogger("kosk.fallback")
T = TypeVar("T")


class FallbackProvider:
    def __init__(self, primary: LLMProvider, backup: LLMProvider, cooldown_seconds: float = 60) -> None:
        self._primary = primary
        self._backup = backup
        self._cooldown = cooldown_seconds
        self._primary_blocked_until = 0.0  # time.monotonic() cinsinden

    async def _run(self, call: Callable[[LLMProvider], Awaitable[T]]) -> T:
        if time.monotonic() >= self._primary_blocked_until:
            try:
                return await call(self._primary)
            except RateLimitError:
                logger.warning("Ana provider'ın kotası doldu; %ss yedek kullanılacak.", self._cooldown)
                self._primary_blocked_until = time.monotonic() + self._cooldown
            except ProviderError as exc:
                # Kota dışı hata (ağ, 5xx...): soğumaya sokmadan bu istek için yedeğe geç.
                logger.warning("Ana provider hata verdi, yedeğe geçiliyor: %s", exc)
        # İki servis de doluysa yedeğin RateLimitError'u yukarı çıkar ve
        # kullanıcıya "biraz sonra tekrar deneyin" denir.
        return await call(self._backup)

    async def chat(self, system: str, messages: list[Message]) -> str:
        return await self._run(lambda provider: provider.chat(system, messages))

    async def structured(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        return await self._run(lambda provider: provider.structured(system, prompt, schema))
