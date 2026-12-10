"""Yerelde çalışan Ollama için provider. Yalnızca geliştirme ve test içindir:
kota yoktur, ama deploy edilen sunucuda Ollama bulunmaz.

Ollama'nın Python paketi yerine doğrudan HTTP API'sini kullanıyoruz; tek uç
(/api/chat) yetiyor ve ne gönderdiğimiz açıkça görülüyor.
"""

import json
from typing import Any

import httpx

from .base import Message, ProviderError
from .schema import to_json_schema


class OllamaProvider:
    def __init__(self, base_url: str, model: str, num_ctx: int) -> None:
        self._model = model
        # Ollama'nın varsayılan bağlam penceresi (4096 token) uzun karakter prompt'umuza
        # yetmez; taşan kısım sessizce kesilir ve model kuralları "unutur".
        self._num_ctx = num_ctx
        # Yerel model ilk çağrıda belleğe yüklenirken yavaş olabilir; süreyi geniş tutuyoruz.
        self._client = httpx.AsyncClient(base_url=base_url, timeout=180)

    async def _chat(self, messages: list[dict[str, str]], **extra: Any) -> str:
        payload = {
            "model": self._model,
            "messages": messages,
            "stream": False,  # cevabı parça parça değil, tek seferde al
            "think": False,   # "düşünen" modellerde düşünme adımını kapat: daha hızlı
            **extra,
        }
        try:
            response = await self._client.post("/api/chat", json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Ollama'ya ulaşılamadı: {exc!r}. Ollama açık mı?") from exc
        if response.status_code != 200:
            raise ProviderError(f"Ollama hatası {response.status_code}: {response.text[:200]}")

        content = response.json().get("message", {}).get("content", "").strip()
        if not content:
            raise ProviderError("Ollama boş cevap döndürdü.")
        return content

    async def chat(self, system: str, messages: list[Message]) -> str:
        # Ollama, OpenAI gibi sistem prompt'unu listenin ilk mesajı olarak alır.
        payload = [{"role": "system", "content": system}]
        payload += [{"role": m.role, "content": m.content} for m in messages]
        return await self._chat(payload, options={"temperature": 0.8, "num_ctx": self._num_ctx})

    async def structured(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        text = await self._chat(
            [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            format=to_json_schema(schema),  # çıktıyı bu şemaya zorlar
            options={"temperature": 0, "num_ctx": self._num_ctx},
        )
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProviderError("Ollama geçerli JSON döndürmedi.") from exc
