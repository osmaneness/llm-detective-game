"""Günlük soru limiti.

Model kotası (Gemini + Groq) bütün oyuncular arasında paylaşılıyor. Tek bir oyuncu
hepsini bitirmesin diye son 24 saatte sorulan soruları iki şekilde sayıyoruz:
  - oyun başına: normal bir oyuncunun takılacağı sınır
  - IP başına: "Yeni oyun"a basarak oyun başı limiti aşmayı engeller; aynı ağı
    paylaşan birkaç kişi için daha geniş tutulur
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import Settings
from .db import QuestionLog

WINDOW = timedelta(hours=24)


def _count_since(db: Session, column, value: str) -> int:
    since = datetime.now(timezone.utc) - WINDOW
    query = select(func.count()).select_from(QuestionLog).where(column == value, QuestionLog.created_at >= since)
    return db.scalar(query) or 0


def remaining_questions(db: Session, settings: Settings, session_id: str, ip: str) -> int:
    """Bu oyuncunun bugün sorabileceği soru sayısı (iki limitin küçüğü)."""
    by_session = settings.daily_questions_per_session - _count_since(db, QuestionLog.session_id, session_id)
    by_ip = settings.daily_questions_per_ip - _count_since(db, QuestionLog.ip, ip)
    return max(0, min(by_session, by_ip))


def record_question(db: Session, session_id: str, ip: str) -> None:
    """Başarıyla cevaplanan bir soruyu kaydeder. commit'i çağıran yapar."""
    db.add(QuestionLog(session_id=session_id, ip=ip))
