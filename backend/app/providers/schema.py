"""Şema dönüştürme. Uygulama şemaları Gemini biçiminde yazar ("OBJECT", "STRING");
Ollama ve Groq standart JSON Schema bekler ("object", "string")."""

from typing import Any


def to_json_schema(schema: Any) -> Any:
    if isinstance(schema, dict):
        converted = {
            key: value.lower() if key == "type" and isinstance(value, str) else to_json_schema(value)
            for key, value in schema.items()
        }
        # Nesnelere şemada olmayan alan eklenmesin.
        if converted.get("type") == "object":
            converted.setdefault("additionalProperties", False)
        return converted
    if isinstance(schema, list):
        return [to_json_schema(item) for item in schema]
    return schema
