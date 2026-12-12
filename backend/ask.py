"""HTTP katmanı ve veritabanı olmadan bir şüpheliye terminalden tek soru sor.

Kullanım (backend klasöründe):
    python ask.py koskte-olum sukru "Konyağı bıraktıktan sonra yukarı çıktın mı?"
    python ask.py koskte-olum sukru "Kerem seni kapıda görmüş?" SUKRU_KAPIDA_2210

İlk argüman hikâye (stories/ altındaki klasör adı), ikincisi şüpheli.
Dördüncü ve sonraki argümanlar dedektifin defterindeki ipucu ID'leridir
(stories/<hikâye>/ipuclari.yaml). Hangi sırların açılacağını bunlar belirler.
Cevabın altında, ipucu çıkarıcının o cevapta bulduğu ipuçları yazılır.
"""

import asyncio
import sys

from app.config import get_settings
from app.extraction import extract_clues
from app.prompts import build_system_prompt
from app.providers.base import Message
from app.providers.factory import create_provider
from app.story import candidate_clues, get_story


async def main() -> None:
    if len(sys.argv) < 4:
        print(__doc__)
        return
    story_id, suspect_id, question, found = sys.argv[1], sys.argv[2], sys.argv[3], set(sys.argv[4:])

    settings = get_settings()
    story = get_story(settings.stories_dir, story_id)
    provider = create_provider(settings)

    reply = await provider.chat(build_system_prompt(story, suspect_id, found), [Message(role="user", content=question)])
    print(reply)

    candidates = candidate_clues(story.clues(), story.secrets(suspect_id), suspect_id, found)
    print("\nİpuçları:", await extract_clues(provider, candidates, question, reply) or "yok")


if __name__ == "__main__":
    asyncio.run(main())
