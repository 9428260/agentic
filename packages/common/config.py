from functools import lru_cache
from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_env: str = "local"
    log_level: str = "INFO"
    api_port: int = 8080
    postgres_dsn: str = "postgresql://user:pass@localhost:5432/energy_ai"
    redis_url: str = "redis://localhost:6379/0"
    timeseries_dsn: str = "postgresql://user:pass@localhost:5432/energy_ts"
    openai_model: str = "gpt-5"
    planner_backend: str = "azure"
    planner_max_tokens: int = 4000
    critic_max_tokens: int = 2500
    default_timezone: str = "Asia/Seoul"
    autonomy_mode: str = "approval"
    runtime_dir: str = str(ROOT_DIR / "data" / "runtime")
    storage_backend: str = "file"
    cache_backend: str = "memory"
    vector_backend: str = "memory"
    vector_dimension: int = 32
    vector_memory_top_k: int = 5
    embedding_provider: str = "azure"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "vector_memory"
    pgvector_table: str = "vector_memory"
    connector_data_dir: str = str(ROOT_DIR / "data" / "connectors")
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_deployment: str | None = None
    azure_openai_api_version: str = "2024-08-01-preview"
    azure_openai_embedding_deployment: str | None = None
    openai_embedding_model: str | None = None
    deepagents_enabled: bool = False
    deepagents_model: str | None = None
    openweather_api_key: str | None = None
    openweather_city: str = "Seoul"
    openweather_lat: float = 37.5665
    openweather_lon: float = 126.9780
    openweather_units: str = "metric"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def load_yaml_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}
