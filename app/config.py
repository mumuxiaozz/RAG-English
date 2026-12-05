from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    app_name: str = "CET English RAG Tutor"
    debug: bool = False
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    jwt_secret: str = "change-this-secret-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_database: str = "cet_rag"
    mysql_user: str = "mysql"
    mysql_password: str = "mjq588988"
    redis_url: str = ""
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    cors_origins: str = "http://localhost:5173"
    retrieval_top_k: int = 5
    auto_reindex_on_startup: bool = True

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def documents_dir(self) -> Path:
        return DATA_DIR / "documents"

    @property
    def vector_store_dir(self) -> Path:
        return DATA_DIR / "vector_store"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.documents_dir.mkdir(parents=True, exist_ok=True)
    settings.vector_store_dir.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return settings
