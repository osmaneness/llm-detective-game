"""Groq için provider. Groq OpenAI uyumlu bir API sunar; doğrudan HTTP ile konuşuyoruz."""

import json
import logging
from typing import Any

import httpx

from .base import Message, ProviderError, RateLimitError
from .schema import to_json_schema

logger = logging.getLogger("kosk.groq")


class GroqProvider:
    def __init__(self, api_key: str, model: str) -> None:
        if not api_key:
            raise ProviderError("GROQ_API_KEY ayarlanmamış.")
        self._model = model
        self._client = httpx.AsyncClient(
            base_url="https://api.groq.com/openai/v1",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=60,
        )

    async def _complete(self, messages: list[dict[str, str]], **extra: Any) -> str:
        payload: dict[str, Any] = {"model": self._model, "messages": messages, **extra}
        if "gpt-oss" in self._model:
            # gpt-oss "düşünen" bir model; düşünme token'ları da kotadan yer.
            # Kısa sorgu cevapları için düşük düşünme yeterli ve daha ucuz.
            # Diğer modeller bu parametreyi tanımaz, o yüzden yalnızca burada eklenir.
            payload["reasoning_effort"] = "low"
        elif "qwen" in self._model:
            payload["reasoning_effort"] = "none"  # Qwen'de düşünmeyi tamamen kapat
        try:
            response = await self._client.post("/chat/completions", json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Groq'a ulaşılamadı: {exc!r}") from exc

        if response.status_code == 429:
            raise RateLimitError("Groq kotası doldu.")
        if response.status_code != 200:
            raise ProviderError(f"Groq hatası {response.status_code}: {response.text[:200]}")

        data = response.json()
        usage = data.get("usage", {})
        logger.info("groq token: girdi=%s çıktı=%s", usage.get("prompt_tokens"), usage.get("completion_tokens"))

        content = (data["choices"][0]["message"].get("content") or "").strip()
        if not content:
            raise ProviderError("Groq boş cevap döndürdü.")
        return content

    async def chat(self, system: str, messages: list[Message]) -> str:
        # OpenAI biçimi: sistem prompt'u listenin ilk mesajı, roller "user"/"assistant".
        payload = [{"role": "system", "content": system}]
        payload += [{"role": m.role, "content": m.content} for m in messages]
        return await self._complete(payload, temperature=0.8)

    async def structured(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        text = await self._complete(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            temperature=0,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "sonuc", "schema": to_json_schema(schema)},
            },
        )
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProviderError("Groq geçerli JSON döndürmedi.") from exc
