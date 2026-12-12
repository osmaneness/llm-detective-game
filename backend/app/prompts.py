"""Bir şüphelinin sistem prompt'unu kurar. Model çağırmaz.

Prompt üç parçadan oluşur:
  1. ortak kurallar            (karakterler/_ortak_kurallar.md)
  2. karakterin temel dosyası  (karakterler/<id>.md) — sır içermez
  3. "Bu sorgudaki durumun"    (karakterler/<id>.sirlar.yaml) — her sırrın kilitli ya da
                               açık metni, dedektifin defterine göre seçilir

Sırrın gerçeği, dedektif gerekli ipucunu bulana kadar prompt'a hiç girmez.
Böylece blöf veya prompt injection ile modelden alınamaz: model onu bilmiyordur.
"""

from .story import Story


def build_system_prompt(story: Story, suspect_id: str, found: set[str]) -> str:
    story.check_suspect(suspect_id)

    characters = story.dir / "karakterler"
    rules = (characters / "_ortak_kurallar.md").read_text(encoding="utf-8").strip()
    dossier = (characters / f"{suspect_id}.md").read_text(encoding="utf-8").strip()

    situation = [
        secret.acik if secret.is_open(found) else secret.kilitli
        for secret in story.secrets(suspect_id)
    ]

    return f"{rules}\n\n{dossier}\n\n## Bu sorgudaki durumun\n\n" + "\n\n".join(situation) + "\n"
