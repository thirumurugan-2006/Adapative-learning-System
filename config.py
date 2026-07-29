import logging
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

# Load environment variables from the project root.
load_dotenv(dotenv_path=ENV_PATH, override=False)


def _get_env(name: str, default: Optional[str] = None) -> Optional[str]:
    """Read an environment variable safely and return a normalized string value."""
    value = os.getenv(name, default)
    if value is None:
        return None
    value = value.strip()
    return value or None


# ==============================
# API Configuration
# ==============================

GROQ_API_KEY = _get_env("GROQ_API_KEY")
GROQ_MODEL = _get_env("GROQ_MODEL", "llama-3.3-70b-versatile")
LLM_MODEL = GROQ_MODEL

# Validate API key presence
if not GROQ_API_KEY:
    logger.warning("GROQ_API_KEY not found in environment variables. AI features will not work.")


def get_active_provider() -> str:
    """Return the preferred AI provider based on available environment configuration."""
    if GROQ_API_KEY:
        return "groq"
    return "none"


def validate_runtime_config(provider: Optional[str] = None) -> None:
    """Ensure required credentials are present before invoking AI-dependent services."""
    selected_provider = provider or get_active_provider()

    if selected_provider == "groq" and not GROQ_API_KEY:
        raise ValueError("Groq API key is missing. Set GROQ_API_KEY in the .env file.")

    if selected_provider == "none":
        logger.warning("No AI provider credentials found. Configure GROQ_API_KEY before using AI features.")


# ==============================
# Project Directories
# ==============================

UPLOAD_FOLDER = str(BASE_DIR / "uploads")
VECTOR_DB_FOLDER = str(BASE_DIR / "vector_db")
DATABASE_FOLDER = str(BASE_DIR / "database")

for folder in (UPLOAD_FOLDER, VECTOR_DB_FOLDER, DATABASE_FOLDER):
    os.makedirs(folder, exist_ok=True)

# ==============================
# File Paths
# ==============================

FAISS_INDEX_PATH = str(Path(VECTOR_DB_FOLDER) / "faiss_index.index")
CHUNKS_PATH = str(Path(VECTOR_DB_FOLDER) / "chunks.pkl")
QUESTIONS_FILE = str(Path(DATABASE_FOLDER) / "questions.json")
REASSESSMENT_QUESTIONS_FILE = str(Path(DATABASE_FOLDER) / "weak_topic_questions.json")
PROGRESS_FILE = str(Path(DATABASE_FOLDER) / "progress.json")

# ==============================
# RAG Configuration
# ==============================

CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
TOP_K = 5

# ==============================
# Upload Configuration
# ==============================

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
ALLOWED_EXTENSIONS = {".pdf"}

# ==============================
# API Configuration
# ==============================

API_TITLE = "Adaptive AI Learning System"
API_VERSION = "1.0.0"

API_DESCRIPTION = """
Adaptive AI Learning System Backend

Features:
- PDF Upload
- Text Extraction
- Chunking
- Embedding Generation
- FAISS Vector Search
- Assessment Generation
- Answer Evaluation
- Personalized Learning Notes
"""
