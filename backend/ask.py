"""HTTP katmanı ve veritabanı olmadan bir şüpheliye terminalden tek soru sor.

Kullanım (backend klasöründe):
    python ask.py sukru "Konyağı bıraktıktan sonra yukarı çıktın mı?"
    python ask.py sukru "Kerem seni kapıda görmüş, ne diyorsun?" SUKRU_KAPIDA_2210

Şüpheliler: nermin, kerem, sukru, selim.
Üçüncü ve sonraki argümanlar dedektifin defterindeki ipucu ID'leridir
(story/ipuclari.yaml). Hangi sırların açılacağını bunlar belirler.
Cevabın altında, ipucu çıkarıcının o cevapta bulduğu ipuçları yazılır.
"""

import asyncio
import sys

from app.config import get_settings
from app.extraction import extract_clues
from app.prompts import build_system_prompt
from app.providers.base import Message
from app.providers.factory import create_provider
from app.story import candidate_clues, load_clues, load_secrets


async def main() -> None:
    if len(sys.argv) < 3:
        print(__doc__)
        return
    suspect_id, question, found = sys.argv[1], sys.argv[2], set(sys.argv[3:])

    settings = get_settings()
    provider = create_provider(settings)

    system = build_system_prompt(settings.story_dir, suspect_id, found)
    reply = await provider.chat(system, [Message(role="user", content=question)])
    print(reply)

    candidates = candidate_clues(
        load_clues(settings.story_dir), load_secrets(settings.story_dir, suspect_id), suspect_id, found
    )
    print("\nİpuçları:", await extract_clues(provider, candidates, question, reply) or "yok")


if __name__ == "__main__":
    asyncio.run(main())
