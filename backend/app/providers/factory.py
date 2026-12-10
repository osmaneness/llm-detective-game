"""Ayarlara göre hangi provider'ın kullanılacağına karar verir.

Uygulamanın geri kalanı yalnızca LLMProvider sözleşmesini tanır; model değiştirmek
için kod değil, .env dosyasındaki LLM_PROVIDER satırı değişir.
"""

from ..config import Settings
from .base import LLMProvider
from .fallback import FallbackProvider
from .gemini import GeminiProvider
from .groq import GroqProvider
from .ollama import OllamaProvider


def create_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "gemini":
        gemini = GeminiProvider(settings.gemini_api_key, settings.gemini_model)
        if not settings.groq_api_key:
            return gemini  # yedek anahtarı yoksa yalnızca Gemini
        groq = GroqProvider(settings.groq_api_key, settings.groq_model)
        return FallbackProvider(gemini, groq)
    if settings.llm_provider == "groq":
        return GroqProvider(settings.groq_api_key, settings.groq_model)
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings.ollama_url, settings.ollama_model, settings.ollama_num_ctx)
    raise ValueError(f"Bilinmeyen LLM_PROVIDER: {settings.llm_provider!r} (gemini | groq | ollama)")
