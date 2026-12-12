"""İpucu çıkarma: şüphelinin cevabında hangi ipuçları açığa çıktı?

Şüpheliyi oynatan çağrıdan AYRI bir model çağrısıdır. Ayrı olmasının iki nedeni var:
  - Şüpheli model ipucu listesini hiç görmez, dolayısıyla sızdıramaz.
  - Burada serbest metin değil, sabit bir ID listesinden seçim istiyoruz
    (structured output); sıcaklık 0 ile tutarlı çalışır.
"""

from .providers.base import LLMProvider
from .story import Clue

SYSTEM = """Bir dedektiflik oyununda hakem yardımcısısın. Sana dedektifin sorusu, \
şüphelinin cevabı ve aday ipuçları verilecek. Görevin, şüphelinin CEVABINDA açıkça \
söylenen ya da doğrulanan ipuçlarını seçmek.

Kurallar:
- Yalnızca şüphelinin cevabına bak. Dedektifin sorusunda geçen bir bilgi, şüpheli onu \
doğrulamadıkça sayılmaz.
- Şüpheli bir şeyi inkâr ediyorsa, "bilmiyorum" diyorsa ya da geçiştiriyorsa o ipucu sayılmaz.
- İpucunun özü cevapta bulunmalı; yalnızca aynı konudan söz edilmesi yetmez.
- Seçtiğin her ipucu için cevapta onu söyleyen cümleyi gösterebilmelisin. Cevapta \
hiç geçmeyen bir bilgiyi, o kişi hakkında doğru olsa bile seçme.
- Emin değilsen seçme. Hiçbiri yoksa boş liste döndür."""


async def extract_clues(
    provider: LLMProvider, candidates: list[Clue], question: str, reply: str
) -> list[str]:
    """Adaylar arasından, bu cevapta açığa çıkan ipuçlarının ID'lerini döndürür."""
    if not candidates:
        return []  # sorulacak bir şey yok; model çağrısını (ve kotayı) harcama

    ids = [clue.id for clue in candidates]
    listing = "\n".join(f"- {clue.id}: {clue.metin}" for clue in candidates)
    prompt = f"ADAY İPUÇLARI\n{listing}\n\nDEDEKTİFİN SORUSU\n{question}\n\nŞÜPHELİNİN CEVABI\n{reply}"

    # enum: model yalnızca aday ID'lerden birini yazabilir, yeni ID uyduramaz.
    schema = {
        "type": "OBJECT",
        "properties": {
            "ipuclari": {"type": "ARRAY", "items": {"type": "STRING", "enum": ids}},
        },
        "required": ["ipuclari"],
    }

    result = await provider.structured(SYSTEM, prompt, schema)

    # Modele güvenme, doğrula: yalnızca aday olan ID'leri, tekrarsız kabul et.
    allowed = set(ids)
    found: list[str] = []
    for clue_id in result.get("ipuclari", []):
        if clue_id in allowed and clue_id not in found:
            found.append(clue_id)
    return found
