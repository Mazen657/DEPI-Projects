
import os
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from the project root
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _resolve_chroma_path() -> str:
    """Use CHROMA_DB_PATH from .env when it exists on this machine (relative paths
    are resolved from the RAG folder). Otherwise fall back to the chroma_db folder
    that ships next to app/, so the project works on any computer."""
    raw = os.getenv("CHROMA_DB_PATH", "").strip()
    if raw:
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = BASE_DIR / candidate
        if candidate.exists():
            return str(candidate)
    return str(BASE_DIR / "chroma_db")


class Settings:
    # ChromaDB
    CHROMA_DB_PATH: str = _resolve_chroma_path()
    CHROMA_COLLECTION: str = os.getenv(
        "CHROMA_COLLECTION",
        "nutrition_knowledge_v2"
    )

    # Embeddings
    EMBEDDING_MODEL: str = os.getenv(
        "EMBEDDING_MODEL",
        "sentence-transformers/all-MiniLM-L6-v2"
    )

    # PostgreSQL
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")

    # Retrieval
    RETRIEVAL_TOP_K: int = int(
        os.getenv("RETRIEVAL_TOP_K", "5")
    )
    # Groq LLM
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "2000"))
    GROQ_MODEL: str = os.getenv(
        "GROQ_MODEL",
        "llama-3.3-70b-versatile"
    )


settings = Settings()
