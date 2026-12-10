"""Bir şüphelinin sistem prompt'unu kurar. Model çağırmaz.

Prompt üç parçadan oluşur:
  1. ortak kurallar            (karakterler/_ortak_kurallar.md)
  2. karakterin temel dosyası  (karakterler/<id>.md) — sır içermez
  3. "Bu sorgudaki durumun"    (karakterler/<id>.sirlar.yaml) — her sırrın kilitli ya da
                               açık metni, dedektifin defterine göre seçilir

Sırrın gerçeği, dedektif gerekli ipucunu bulana kadar prompt'a hiç girmez.
Böylece blöf veya prompt injection ile modelden alınamaz: model onu bilmiyordur.
"""

from pathlib import Path

from .story import check_suspect, load_secrets


def build_system_prompt(story_dir: Path, suspect_id: str, found: set[str]) -> str:
    check_suspect(suspect_id)

    characters = story_dir / "karakterler"
    rules = (characters / "_ortak_kurallar.md").read_text(encoding="utf-8").strip()
    dossier = (characters / f"{suspect_id}.md").read_text(encoding="utf-8").strip()

    situation = [
        secret.acik if secret.is_open(found) else secret.kilitli
        for secret in load_secrets(story_dir, suspect_id)
    ]

    return f"{rules}\n\n{dossier}\n\n## Bu sorgudaki durumun\n\n" + "\n\n".join(situation) + "\n"
