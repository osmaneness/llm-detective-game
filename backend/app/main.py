"""FastAPI uygulaması ve uçları."""

import logging
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import Accusation, ChatMessage, FoundClue, GameSession, create_tables, get_db
from .accusation import judge_reasoning, outcome_of
from .extraction import extract_clues
from .limits import record_question, remaining_questions
from .prompts import build_system_prompt
from .providers.base import LLMProvider, Message, ProviderError, RateLimitError
from .providers.factory import create_provider
from .story import (
    SCENE_REPORT,
    Story,
    UnknownStoryError,
    candidate_clues,
    get_story,
    list_stories,
    starting_clue_ids,
)

logger = logging.getLogger("kosk")


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()  # uygulama açılırken tablolar yoksa oluştur
    yield


app = FastAPI(title="LLM Dedektif", lifespan=lifespan)

# Tarayıcı, farklı adresteki (Vite / Vercel) frontend'in bu API'yi çağırmasına
# ancak burada izin verilirse izin verir.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@lru_cache
def get_provider() -> LLMProvider:
    # Tek bir istemci oluşturulur ve tüm isteklerde paylaşılır.
    # Depends ile verildiği için testte sahte bir provider'la değiştirilebilir.
    return create_provider(get_settings())


# ---------- İstek ve cevap biçimleri ----------


class StoryInfo(BaseModel):
    """Ana menüdeki bir hikâye kartı. Spoiler içermez."""

    id: str
    title: str
    setting: str  # zaman ve yer
    summary: str
    tags: list[str]
    accuse_hint: str  # suçlama formundaki yer tutucu metin


class SuspectInfo(BaseModel):
    id: str
    name: str
    role: str


class NotebookEntry(BaseModel):
    id: str
    text: str
    source: str  # "Olay yeri tutanağı" ya da şüphelinin adı


class Verdict(BaseModel):
    """Suçlamanın sonucu ve oyun sonu ekranında gösterilecek her şey."""

    accused_name: str
    outcome: str  # tam | kazandin | yontem_yanlis | yanlis_kisi
    title: str
    summary: str
    killer_ok: bool
    method_ok: bool
    motive_ok: bool
    epilogue: str
    critical_found: int
    critical_total: int
    questions_asked: int


class GameState(BaseModel):
    session_id: str
    story: StoryInfo
    suspects: list[SuspectInfo]
    scene_report: str
    notebook: list[NotebookEntry]
    messages: dict[str, list[Message]]  # şüpheli id'si -> o şüpheliyle konuşma
    verdict: Verdict | None  # suçlama yapıldıysa sonuç; yapılmadıysa null
    remaining_questions: int  # bugün sorulabilecek soru sayısı


class CreateSessionRequest(BaseModel):
    story_id: str


class ChatRequest(BaseModel):
    suspect_id: str
    message: str = Field(min_length=1)


class AccuseRequest(BaseModel):
    suspect_id: str
    reasoning: str = Field(min_length=1, max_length=1500)


class ChatResponse(BaseModel):
    reply: str
    new_clues: list[NotebookEntry]
    remaining_questions: int


# ---------- Yardımcılar ----------


def client_ip(request: Request) -> str:
    # Deploy'da uvicorn --proxy-headers ile çalışınca bu, proxy'nin değil oyuncunun
    # adresi olur (X-Forwarded-For başlığından okunur).
    return request.client.host if request.client else "bilinmiyor"


def story_info(story: Story) -> StoryInfo:
    return StoryInfo(
        id=story.id,
        title=story.baslik,
        setting=story.zaman_yer,
        summary=story.ozet,
        tags=list(story.etiketler),
        accuse_hint=story.suclama_ipucu,
    )


def story_or_404(settings: Settings, story_id: str) -> Story:
    try:
        return get_story(settings.stories_dir, story_id)
    except UnknownStoryError:
        raise HTTPException(404, "Böyle bir hikâye yok.")


def get_session_or_404(session_id: str, db: Session) -> GameSession:
    session = db.get(GameSession, session_id)
    if session is None:
        raise HTTPException(404, "Oyun bulunamadı.")
    return session


def found_clue_rows(session_id: str, db: Session) -> list[FoundClue]:
    query = select(FoundClue).where(FoundClue.session_id == session_id).order_by(FoundClue.id)
    return list(db.scalars(query))


def to_entry(story: Story, row: FoundClue, clue_text: str) -> NotebookEntry:
    if row.source == SCENE_REPORT:
        source = "Olay yeri tutanağı"
    else:
        source = story.suspects[row.source]["name"]
    return NotebookEntry(id=row.clue_id, text=clue_text, source=source)


def get_accusation(session_id: str, db: Session) -> Accusation | None:
    return db.scalar(select(Accusation).where(Accusation.session_id == session_id))


def build_verdict(accusation: Accusation, db: Session, story: Story) -> Verdict:
    """Kayıtlı suçlamadan oyun sonu ekranının verisini üretir.

    Çözüm metni (epilog) yalnızca burada, yani suçlama yapıldıktan sonra dışarı çıkar.
    """
    solution = story.solution()
    clues = story.clues()
    result = solution.sonuclar[
        outcome_of(accusation.killer_ok, accusation.method_ok, accusation.motive_ok)
    ]

    critical = {clue.id for clue in clues.values() if clue.tur == "kritik"}
    found = {row.clue_id for row in found_clue_rows(accusation.session_id, db)}
    questions = db.scalars(
        select(ChatMessage.id).where(
            ChatMessage.session_id == accusation.session_id, ChatMessage.role == "user"
        )
    ).all()

    return Verdict(
        accused_name=story.suspects[accusation.suspect_id]["name"],
        outcome=outcome_of(accusation.killer_ok, accusation.method_ok, accusation.motive_ok),
        title=result["baslik"],
        summary=result["metin"],
        killer_ok=accusation.killer_ok,
        method_ok=accusation.method_ok,
        motive_ok=accusation.motive_ok,
        epilogue=solution.epilog,
        critical_found=len(critical & found),
        critical_total=len(critical),
        questions_asked=len(questions),
    )


def build_state(session: GameSession, db: Session, settings: Settings, ip: str) -> GameState:
    story = story_or_404(settings, session.story_id)
    clues = story.clues()
    notebook = [
        to_entry(story, row, clues[row.clue_id].metin)
        for row in found_clue_rows(session.id, db)
        if row.clue_id in clues
    ]

    messages: dict[str, list[Message]] = {suspect_id: [] for suspect_id in story.suspects}
    query = select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.id)
    for row in db.scalars(query):
        messages[row.suspect_id].append(Message(role=row.role, content=row.content))

    accusation = get_accusation(session.id, db)
    return GameState(
        session_id=session.id,
        story=story_info(story),
        suspects=[SuspectInfo(id=sid, **info) for sid, info in story.suspects.items()],
        scene_report=story.scene_report(),
        notebook=notebook,
        messages=messages,
        verdict=build_verdict(accusation, db, story) if accusation else None,
        remaining_questions=remaining_questions(db, settings, session.id, ip),
    )


# ---------- Uçlar ----------


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/stories", response_model=list[StoryInfo])
def stories(settings: Settings = Depends(get_settings)) -> list[StoryInfo]:
    """Ana menüdeki hikâye listesi."""
    return [story_info(story) for story in list_stories(settings.stories_dir)]


@app.post("/api/sessions", response_model=GameState)
def create_session(
    body: CreateSessionRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GameState:
    """Seçilen hikâyede yeni oyun başlatır. Tutanaktaki ipuçları deftere hazır gelir."""
    story = story_or_404(settings, body.story_id)
    session = GameSession(story_id=story.id)
    db.add(session)
    db.flush()  # session.id'nin oluşması için
    for clue_id in starting_clue_ids(story.clues()):
        db.add(FoundClue(session_id=session.id, clue_id=clue_id, source=SCENE_REPORT))
    db.commit()
    return build_state(session, db, settings, client_ip(request))


@app.get("/api/sessions/{session_id}", response_model=GameState)
def get_session(
    session_id: str,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> GameState:
    """Sayfa yenilenince oyunun kaldığı yeri geri verir."""
    return build_state(get_session_or_404(session_id, db), db, settings, client_ip(request))


@app.post("/api/sessions/{session_id}/chat", response_model=ChatResponse)
async def chat(
    session_id: str,
    request: ChatRequest,
    http: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_provider),
) -> ChatResponse:
    session = get_session_or_404(session_id, db)
    story = story_or_404(settings, session.story_id)
    if get_accusation(session.id, db):
        raise HTTPException(409, "Dosya kapandı; artık soru sorulamaz.")
    suspect_id = request.suspect_id
    question = request.message.strip()

    # Günlük limit, model çağrılmadan ÖNCE kontrol edilir: limit dolduysa kota harcanmaz.
    ip = client_ip(http)
    remaining = remaining_questions(db, settings, session.id, ip)
    if remaining <= 0:
        raise HTTPException(429, "Bugünlük soru hakkınız doldu. Yarın kaldığınız yerden devam edebilirsiniz.")

    if suspect_id not in story.suspects:
        raise HTTPException(404, "Böyle bir şüpheli yok.")
    if not question:
        raise HTTPException(422, "Mesaj boş olamaz.")
    if len(question) > settings.max_message_chars:
        raise HTTPException(422, f"Mesaj en fazla {settings.max_message_chars} karakter olabilir.")

    # 1) Defter: bu oyunda şimdiye kadar bulunan ipuçları. İstemciden değil,
    #    veritabanından gelir; oyuncu defterine elle ipucu ekleyemez.
    found = {row.clue_id for row in found_clue_rows(session.id, db)}

    # 2) Bu şüpheliyle geçmiş konuşma (son N mesaj) + yeni soru.
    query = (
        select(ChatMessage)
        .where(ChatMessage.session_id == session.id, ChatMessage.suspect_id == suspect_id)
        .order_by(ChatMessage.id.desc())
        .limit(settings.max_history_messages)
    )
    history = [Message(role=row.role, content=row.content) for row in reversed(list(db.scalars(query)))]
    while history and history[0].role != "user":  # konuşma oyuncu mesajıyla başlamalı
        history.pop(0)
    history.append(Message(role="user", content=question))

    # 3) Şüphelinin cevabı. Prompt, deftere göre açılan sırlarla kurulur.
    system = build_system_prompt(story, suspect_id, found)
    try:
        reply = await provider.chat(system, history)
    except RateLimitError:
        # Ana servis de yedek de dolu.
        raise HTTPException(503, "Şüpheliler biraz dinleniyor; bir dakika sonra tekrar deneyin.")
    except ProviderError:
        logger.exception("Şüpheli cevabı alınamadı")
        raise HTTPException(502, "Şüpheliden cevap alınamadı.")

    # 4) Cevapta hangi ipuçları açığa çıktı? Bu adım başarısız olursa sohbeti
    #    bozmuyoruz: cevap yine gösterilir, yalnızca bu turda deftere bir şey düşmez.
    clues = story.clues()
    candidates = candidate_clues(clues, story.secrets(suspect_id), suspect_id, found)
    try:
        new_ids = await extract_clues(provider, candidates, question, reply)
    except ProviderError as exc:
        logger.warning("İpucu çıkarılamadı: %s", exc)
        new_ids = []

    # 5) Soru, cevap ve yeni ipuçlarını tek işlemde kaydet.
    db.add(ChatMessage(session_id=session.id, suspect_id=suspect_id, role="user", content=question))
    db.add(ChatMessage(session_id=session.id, suspect_id=suspect_id, role="assistant", content=reply))
    new_rows = [FoundClue(session_id=session.id, clue_id=cid, source=suspect_id) for cid in new_ids]
    db.add_all(new_rows)
    record_question(db, session.id, ip)  # yalnızca cevaplanan soru sayılır
    db.commit()

    return ChatResponse(
        reply=reply,
        new_clues=[to_entry(story, row, clues[row.clue_id].metin) for row in new_rows],
        remaining_questions=remaining - 1,
    )


@app.post("/api/sessions/{session_id}/accuse", response_model=Verdict)
async def accuse(
    session_id: str,
    request: AccuseRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_provider),
) -> Verdict:
    """Oyuncunun tek suçlama hakkı. Sonuç kaydedilir ve oyun biter."""
    session = get_session_or_404(session_id, db)
    story = story_or_404(settings, session.story_id)
    if get_accusation(session.id, db):
        raise HTTPException(409, "Bu oyunda suçlama zaten yapıldı.")
    if request.suspect_id not in story.suspects:
        raise HTTPException(404, "Böyle bir şüpheli yok.")
    reasoning = request.reasoning.strip()
    if not reasoning:
        raise HTTPException(422, "Gerekçe boş olamaz.")

    solution = story.solution()
    killer_ok = request.suspect_id == solution.katil  # model değil, kod karar verir

    # Yanlış kişi suçlandıysa gerekçeye bakmanın anlamı yok; kotayı harcama.
    method_ok = motive_ok = False
    if killer_ok:
        try:
            method_ok, motive_ok = await judge_reasoning(provider, solution, reasoning)
        except RateLimitError:
            # Hiçbir şey kaydetmedik: oyuncu hakkını kaybetmeden tekrar deneyebilir.
            raise HTTPException(429, "Savcılık şu an meşgul, biraz sonra tekrar deneyin.")
        except ProviderError:
            logger.exception("Suçlama değerlendirilemedi")
            raise HTTPException(502, "Suçlama değerlendirilemedi, tekrar deneyin.")

    accusation = Accusation(
        session_id=session.id,
        suspect_id=request.suspect_id,
        reasoning=reasoning,
        killer_ok=killer_ok,
        method_ok=method_ok,
        motive_ok=motive_ok,
    )
    db.add(accusation)
    db.commit()
    return build_verdict(accusation, db, story)
