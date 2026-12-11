"""Configuration centralisée, lue depuis les variables d'environnement (.env)."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    llm_base_url: str = os.getenv("LLM_BASE_URL", "https://api.mistral.ai/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "mistral-small-latest")
    db_path: Path = ROOT / os.getenv("AIRR_DB_PATH", "data/airr.duckdb")
    chroma_path: Path = ROOT / os.getenv("CHROMA_PATH", "data/chroma")
    embed_model: str = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
    docs_dir: Path = ROOT / "docs"
    max_rows: int = 20


settings = Settings()
