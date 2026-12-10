"""Provider katmanının ortak sözleşmesi.

Uygulamanın geri kalanı yalnızca bu dosyadaki tipleri tanır; Gemini'ye veya
Groq'a özgü hiçbir şey buradan dışarı sızmaz.
"""

from typing import Any, Literal, Protocol

from pydantic import BaseModel


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ProviderError(Exception):
    """Model cevap veremedi."""


class RateLimitError(ProviderError):
    """Kota doldu. İleride yedek provider'a geçiş bu hataya bakacak."""


class LLMProvider(Protocol):
    async def chat(self, system: str, messages: list[Message]) -> str:
        """Sistem prompt'u ve konuşma geçmişini alır, modelin cevabını döndürür."""
        ...

    async def structured(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Tek bir prompt'a, verilen JSON şemasına uyan bir nesneyle cevap verir."""
        ...
