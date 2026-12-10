"""Hikâye dosyalarını okur ve oyunun kurallarını (hangi ipucu ne zaman alınabilir) uygular.

Buradaki hiçbir şey model çağırmaz; hepsi saf veri ve küme işlemleri.
"""

from dataclasses import dataclass
from pathlib import Path

import yaml

# İzin verilen şüpheliler. suspect_id istemciden geldiği için dosya adını doğrudan
# ondan üretmiyoruz; bu sözlükte olmayan her şey reddedilir.
SUSPECTS: dict[str, dict[str, str]] = {
    "nermin": {"name": "Nermin Hanım", "role": "Eşi"},
    "kerem": {"name": "Kerem", "role": "Yeğeni"},
    "sukru": {"name": "Şükrü Usta", "role": "Kâhya"},
    "selim": {"name": "Dr. Selim", "role": "Aile doktoru"},
}

SCENE_REPORT = "tutanak"  # başlangıç ipuçlarının kaynağı


class UnknownSuspectError(ValueError):
    pass


@dataclass(frozen=True)
class Clue:
    id: str
    tur: str  # baslangic | kritik | yaniltmaca
    metin: str
    kaynaklar: frozenset[str]


@dataclass(frozen=True)
class Secret:
    id: str
    acar: frozenset[str]   # bu ipuçlarından biri defterdeyse sır açılır
    verir: frozenset[str]  # yalnızca sır açıkken alınabilecek ipuçları
    kilitli: str
    acik: str

    def is_open(self, found: set[str]) -> bool:
        return bool(self.acar & found)


@dataclass(frozen=True)
class Solution:
    katil: str
    yontem: str
    sebep: str
    sonuclar: dict[str, dict[str, str]]  # sonuç anahtarı -> {baslik, metin}
    epilog: str


def load_solution(story_dir: Path) -> Solution:
    raw = yaml.safe_load((story_dir / "cozum.yaml").read_text(encoding="utf-8"))
    return Solution(
        katil=raw["katil"],
        yontem=raw["yontem"].strip(),
        sebep=raw["sebep"].strip(),
        sonuclar=raw["sonuclar"],
        epilog=raw["epilog"].strip(),
    )


def check_suspect(suspect_id: str) -> None:
    if suspect_id not in SUSPECTS:
        raise UnknownSuspectError(suspect_id)


def load_clues(story_dir: Path) -> dict[str, Clue]:
    raw = yaml.safe_load((story_dir / "ipuclari.yaml").read_text(encoding="utf-8"))
    return {
        item["id"]: Clue(item["id"], item["tur"], item["metin"], frozenset(item["kaynaklar"]))
        for item in raw
    }


def load_secrets(story_dir: Path, suspect_id: str) -> list[Secret]:
    check_suspect(suspect_id)
    path = story_dir / "karakterler" / f"{suspect_id}.sirlar.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    return [
        Secret(
            id=item["id"],
            acar=frozenset(item["acar"]),
            verir=frozenset(item.get("verir", [])),
            kilitli=item["kilitli"].strip(),
            acik=item["acik"].strip(),
        )
        for item in raw
    ]


def starting_clue_ids(clues: dict[str, Clue]) -> list[str]:
    """Oyun başında tutanaktan deftere düşen ipuçları."""
    return [clue.id for clue in clues.values() if clue.tur == "baslangic"]


def candidate_clues(
    clues: dict[str, Clue], secrets: list[Secret], suspect_id: str, found: set[str]
) -> list[Clue]:
    """Bu şüphelinin ŞU AN verebileceği, henüz defterde olmayan ipuçları.

    Kilitli bir sırrın arkasındaki ipuçları aday değildir. Böylece ipucu çıkarıcı
    yanılsa bile (örneğin bir inkârı itiraf sansa) o ipucunu deftere yazamaz.
    """
    locked: set[str] = set()
    for secret in secrets:
        if not secret.is_open(found):
            locked |= secret.verir
    return [
        clue
        for clue in clues.values()
        if suspect_id in clue.kaynaklar and clue.id not in found and clue.id not in locked
    ]
