"""Uygulama ayarları. Değerler ortam değişkenlerinden veya backend/.env dosyasından okunur."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Hangi model servisi kullanılsın: gemini (deploy; GROQ_API_KEY varsa Groq yedekli)
    # | groq | ollama (yerelde test)
    llm_provider: str = "gemini"

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    groq_api_key: str = ""
    # Önizleme modeli: Groq kaldırırsa "openai/gpt-oss-120b" yazılır.
    groq_model: str = "qwen/qwen3.8-27b"

    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_num_ctx: int = 8192  # bağlam penceresi (token)
    cors_origins: str = "http://localhost:5173"
    debug: bool = False
    # Boş bırakılırsa backend klasöründe game.db adlı bir SQLite dosyası kullanılır.
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'game.db').as_posix()}"

    # Sohbet sınırları
    max_message_chars: int = 500   # oyuncunun tek mesajı
    max_history_messages: int = 20  # modele giden son mesaj sayısı

    # Günlük soru limitleri (son 24 saat). Kota tüm oyuncular arasında paylaşıldığı için
    # tek bir oyuncu hepsini bitiremesin. IP limiti, "Yeni oyun" ile aşılmasını engeller.
    daily_questions_per_session: int = 40
    daily_questions_per_ip: int = 100

    stories_dir: Path = BACKEND_DIR / "stories"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    # lru_cache: .env bir kez okunur, her istekte aynı nesne döner.
    return Settings()
