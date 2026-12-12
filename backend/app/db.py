"""Veritabanı: bağlantı ve tablolar.

Yerelde kurulum gerektirmesin diye varsayılan SQLite dosyasıdır; DATABASE_URL
verilirse (Render/Railway) PostgreSQL kullanılır. SQLAlchemy ikisine de aynı kodla
konuşur.
"""

import uuid
from collections.abc import Iterator
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import get_settings


def _normalize_url(url: str) -> str:
    # Barındırma servisleri "postgres://" ya da "postgresql://" verir;
    # SQLAlchemy'ye psycopg (v3) sürücüsünü kullanmasını açıkça söylüyoruz.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


_url = _normalize_url(get_settings().database_url)
# SQLite varsayılan olarak bağlantıyı tek thread'e kilitler; FastAPI istekleri
# farklı thread'lerde çalıştırabildiği için bu kilidi kaldırıyoruz.
_connect_args = {"check_same_thread": False} if _url.startswith("sqlite") else {}
engine = create_engine(_url, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def _now() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_STORY = "koskte-olum"


class Base(DeclarativeBase):
    pass


class GameSession(Base):
    """Bir oyuncunun bir oyunu. id tahmin edilemez bir UUID'dir ve oyuncunun anahtarıdır."""

    __tablename__ = "game_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    # Hangi hikâye oynanıyor. Çoklu hikâyeden önce açılan oyunlar ilk hikâyedir.
    story_id: Mapped[str] = mapped_column(String(40), default=DEFAULT_STORY, server_default=DEFAULT_STORY)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ChatMessage(Base):
    """Sorgu odasındaki tek bir mesaj. Her şüphelinin konuşması ayrı tutulur."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id"), index=True)
    suspect_id: Mapped[str] = mapped_column(String(20))
    role: Mapped[str] = mapped_column(String(10))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class FoundClue(Base):
    """Dedektif defterindeki bir ipucu."""

    __tablename__ = "found_clues"
    # Aynı ipucu bir oyunda deftere iki kez yazılamaz.
    __table_args__ = (UniqueConstraint("session_id", "clue_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id"), index=True)
    clue_id: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(20))  # şüpheli id'si ya da "tutanak"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Accusation(Base):
    """Oyuncunun suçlaması. Oyun başına tek hak: session_id benzersizdir."""

    __tablename__ = "accusations"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("game_sessions.id"), unique=True)
    suspect_id: Mapped[str] = mapped_column(String(20))
    reasoning: Mapped[str] = mapped_column(Text)
    killer_ok: Mapped[bool]
    method_ok: Mapped[bool]
    motive_ok: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class QuestionLog(Base):
    """Sorulan her sorunun kaydı; günlük limit bundan sayılır.

    Ayrı tablo olmasının nedeni: chat_messages'a sütun eklemek, mevcut veritabanında
    şema değişikliği (migration) gerektirirdi. Yeni tablo create_all ile oluşur.
    """

    __tablename__ = "question_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(36), index=True)
    ip: Mapped[str] = mapped_column(String(45), index=True)  # IPv6 en fazla 45 karakter
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


def create_tables() -> None:
    # Tablolar yoksa oluşturur. create_all var olan tabloya sütun EKLEMEZ.
    Base.metadata.create_all(engine)
    _add_story_column()


def _add_story_column() -> None:
    """Küçük, elle yazılmış bir migration.

    Canlı veritabanındaki game_sessions tablosu story_id sütunu yokken oluşturuldu.
    Tek bir sütun için Alembic kurmak yerine açılışta kontrol edip ekliyoruz;
    varsayılan değer sayesinde eski oyunlar ilk hikâyeye ait sayılır. SQLite ve
    PostgreSQL ikisi de bu ALTER TABLE biçimini destekler. Şema daha çok
    değişmeye başlarsa doğru araç Alembic olur.
    """
    columns = {column["name"] for column in inspect(engine).get_columns("game_sessions")}
    if "story_id" not in columns:
        with engine.begin() as conn:
            conn.execute(text(
                f"ALTER TABLE game_sessions ADD COLUMN story_id VARCHAR(40) NOT NULL DEFAULT '{DEFAULT_STORY}'"
            ))


def get_db() -> Iterator[Session]:
    """Her istek için bir veritabanı oturumu açar, istek bitince kapatır."""
    with SessionLocal() as db:
        yield db
