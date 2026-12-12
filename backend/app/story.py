"""Hikâye dosyalarını okur ve oyunun kurallarını (hangi ipucu ne zaman alınabilir) uygular.

Her hikâye stories/<id>/ altında bir klasördür:
  hikaye.yaml            menüde görünen bilgiler ve şüpheli listesi (spoiler yok)
  olay_yeri_tutanagi.md  oyunun başında gösterilen tutanak
  ipuclari.yaml          bütün ipuçları ve kimden alınabilecekleri
  cozum.yaml             katil, hakem ölçütleri, sonuç metinleri, epilog
  karakterler/           ortak kurallar, her şüphelinin dosyası ve sırları

Yeni hikâye eklemek kod değişikliği gerektirmez; yeni bir klasör yeterlidir.
Buradaki hiçbir şey model çağırmaz; hepsi saf veri ve küme işlemleri.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

SCENE_REPORT = "tutanak"  # başlangıç ipuçlarının kaynağı

# Hikâye ve şüpheli kimlikleri istemciden gelir. Dosya yoluna dönüşmeden önce
# hem biçimi hem de gerçekten var olup olmadıkları kontrol edilir.
_ID = re.compile(r"^[a-z0-9-]{1,40}$")


class UnknownStoryError(ValueError):
    pass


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
    hakem_yontem: str  # hakem modelin yöntem için ölçütü
    hakem_sebep: str   # hakem modelin sebep için ölçütü
    sonuclar: dict[str, dict[str, str]]  # sonuç anahtarı -> {baslik, metin}
    epilog: str


@dataclass(frozen=True)
class Story:
    id: str
    dir: Path
    baslik: str
    zaman_yer: str
    ozet: str
    etiketler: tuple[str, ...]
    sira: int
    suclama_ipucu: str
    suspects: dict[str, dict[str, str]]  # şüpheli id'si -> {name, role}, sıralı

    def check_suspect(self, suspect_id: str) -> None:
        if suspect_id not in self.suspects:
            raise UnknownSuspectError(suspect_id)

    def scene_report(self) -> str:
        return (self.dir / "olay_yeri_tutanagi.md").read_text(encoding="utf-8")

    def clues(self) -> dict[str, Clue]:
        raw = yaml.safe_load((self.dir / "ipuclari.yaml").read_text(encoding="utf-8"))
        return {
            item["id"]: Clue(item["id"], item["tur"], item["metin"], frozenset(item["kaynaklar"]))
            for item in raw
        }

    def secrets(self, suspect_id: str) -> list[Secret]:
        self.check_suspect(suspect_id)
        path = self.dir / "karakterler" / f"{suspect_id}.sirlar.yaml"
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

    def solution(self) -> Solution:
        raw = yaml.safe_load((self.dir / "cozum.yaml").read_text(encoding="utf-8"))
        return Solution(
            katil=raw["katil"],
            yontem=raw["yontem"].strip(),
            sebep=raw["sebep"].strip(),
            hakem_yontem=raw["hakem_yontem"].strip(),
            hakem_sebep=raw["hakem_sebep"].strip(),
            sonuclar=raw["sonuclar"],
            epilog=raw["epilog"].strip(),
        )


def _read_story(story_dir: Path) -> Story:
    raw = yaml.safe_load((story_dir / "hikaye.yaml").read_text(encoding="utf-8"))
    return Story(
        id=story_dir.name,
        dir=story_dir,
        baslik=raw["baslik"],
        zaman_yer=raw["zaman_yer"],
        ozet=raw["ozet"].strip(),
        etiketler=tuple(str(tag) for tag in raw.get("etiketler", [])),
        sira=raw.get("sira", 99),
        suclama_ipucu=raw.get("suclama_ipucu", "Nasıl yaptı? Sebebi neydi?"),
        suspects={s["id"]: {"name": s["ad"], "role": s["rol"]} for s in raw["supheliler"]},
    )


@lru_cache
def list_stories(stories_dir: Path) -> tuple[Story, ...]:
    """hikaye.yaml dosyası olan her klasör bir hikâyedir. Sunucu açıkken önbellekte tutulur."""
    found = [
        _read_story(path)
        for path in stories_dir.iterdir()
        if path.is_dir() and _ID.match(path.name) and (path / "hikaye.yaml").is_file()
    ]
    return tuple(sorted(found, key=lambda story: (story.sira, story.id)))


def get_story(stories_dir: Path, story_id: str) -> Story:
    for story in list_stories(stories_dir):
        if story.id == story_id:
            return story
    raise UnknownStoryError(story_id)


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
