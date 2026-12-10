"""Gemini API için provider."""

import json
import logging
from typing import Any

from google import genai
from google.genai import errors, types

from .base import Message, ProviderError, RateLimitError

logger = logging.getLogger("kosk.gemini")


class GeminiProvider:
    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ProviderError("GEMINI_API_KEY ayarlanmamış.")
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def _generate(self, contents: Any, config: types.GenerateContentConfig) -> str:
        """İki metodun ortak kısmı: çağrıyı yap, hataları kendi hata tiplerimize çevir."""
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model, contents=contents, config=config
            )
        except errors.APIError as exc:
            if exc.code == 429:
                raise RateLimitError("Gemini kotası doldu.") from exc
            raise ProviderError(f"Gemini hatası {exc.code}: {exc.message}") from exc

        usage = response.usage_metadata
        if usage:
            logger.info("gemini token: girdi=%s çıktı=%s", usage.prompt_token_count, usage.candidates_token_count)

        # Güvenlik filtresi veya boş cevap durumunda .text None olabilir.
        if not response.text:
            raise ProviderError("Gemini boş cevap döndürdü.")
        return response.text.strip()

    async def chat(self, system: str, messages: list[Message]) -> str:
        # Bizim nötr mesajlarımızı Gemini'nin biçimine çevir:
        # Gemini karşı tarafa "assistant" değil "model" der.
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part(text=m.content)],
            )
            for m in messages
        ]
        config = types.GenerateContentConfig(
            system_instruction=system,  # sistem prompt'u mesaj listesinde değil, ayrı alanda
            temperature=0.8,
        )
        return await self._generate(contents, config)

    async def structured(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.0,  # sınıflandırma işi: yaratıcılık değil tutarlılık istiyoruz
            response_mime_type="application/json",
            response_schema=schema,  # model bu şemanın dışına çıkamaz
        )
        text = await self._generate(prompt, config)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProviderError("Gemini geçerli JSON döndürmedi.") from exc
