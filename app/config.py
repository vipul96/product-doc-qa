from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
CHROMA_DIR = DATA_DIR / "chroma"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_size: int = 800
    chunk_overlap: int = 100
    top_k: int = 5

    use_ollama: bool = False
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout: float = 45.0
    ollama_top_k: int = 5
    ollama_context_chunks: int = 2
    ollama_max_chunk_chars: int = 400
    ollama_num_predict: int = 150
    ollama_num_ctx: int = 1536
    ollama_keep_alive: str = "10m"
    ollama_confidence_threshold: float = 0.72

    admin_username: str = "admin"
    admin_password: str = "changeme"


settings = Settings()

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
