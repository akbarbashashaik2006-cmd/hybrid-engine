"""
Central configuration for Code Review Copilot.
All values are overridable via environment variables (.env file).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


# --- GitHub ---
def get_github_token() -> str:
    load_dotenv(override=True)
    return os.getenv("GITHUB_TOKEN", "")

GITHUB_TOKEN = get_github_token()
GITHUB_WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET", "")
GITHUB_API_BASE = "https://api.github.com"

# --- Ollama (local LLM) ---
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")                       # reasoning model for review
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")   # embedding model for RAG

# --- Storage ---
BASE_DIR = Path(__file__).resolve().parent
REPO_CACHE_DIR = Path(os.getenv("REPO_CACHE_DIR", BASE_DIR / "repo_cache"))
CHROMA_PERSIST_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", BASE_DIR / "chroma_db"))

REPO_CACHE_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_PERSIST_DIR.mkdir(parents=True, exist_ok=True)

# --- Review tuning ---
MAX_FILES_PER_REVIEW = int(os.getenv("MAX_FILES_PER_REVIEW", "20"))
TOP_K_CONTEXT = int(os.getenv("TOP_K_CONTEXT", "3"))

CODE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".go", ".rb",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".php", ".rs", ".kt", ".swift",
}
IGNORE_DIR_NAMES = {
    ".git", "node_modules", "venv", ".venv", "__pycache__",
    "dist", "build", ".next", "target", "vendor",
}
IGNORE_FILE_NAMES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock",
    "Cargo.lock", "Pipfile.lock", "poetry.lock", "go.sum",
}
MAX_PARALLEL_WORKERS = int(os.getenv("MAX_PARALLEL_WORKERS", "3"))

# --- Server ---
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))


def validate() -> list[str]:
    """Return a list of missing required config keys. Empty list = OK to run."""
    missing = []
    if not GITHUB_TOKEN:
        missing.append("GITHUB_TOKEN")
    return missing
