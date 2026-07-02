"""
Builds and queries a local vector index over a repository's codebase so the
review agent can ground its feedback in the project's actual conventions
(naming patterns, existing helpers, error-handling style) instead of
reviewing each diff in total isolation.

Fully local: Ollama for embeddings, ChromaDB for storage. No external
vector DB service or API key required.
"""

import logging
import shutil
import subprocess
from pathlib import Path

import chromadb
from llama_index.core import (
    Settings,
    SimpleDirectoryReader,
    StorageContext,
    VectorStoreIndex,
)
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore

import config

log = logging.getLogger("code-review-copilot")

Settings.llm = Ollama(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_HOST, request_timeout=120)
Settings.embed_model = OllamaEmbedding(model_name=config.OLLAMA_EMBED_MODEL, base_url=config.OLLAMA_HOST)


def _find_git() -> str | None:
    """Return the path to the git executable, or None if not installed."""
    return shutil.which("git")


def clone_or_update_repo(owner: str, repo: str, clone_url: str) -> Path | None:
    """Shallow-clones a repo on first sight, pulls latest on subsequent calls.
    Returns None if git is not installed — the pipeline can still review
    without RAG context in that case."""
    git = _find_git()
    if git is None:
        log.warning("git is not installed or not in PATH — skipping repo clone (RAG context will be unavailable)")
        return None

    local_path = config.REPO_CACHE_DIR / f"{owner}__{repo}"

    if (local_path / ".git").exists():
        subprocess.run([git, "-C", str(local_path), "pull", "--ff-only"], check=False, capture_output=True)
    else:
        subprocess.run(
            [git, "clone", "--depth", "1", clone_url, str(local_path)],
            check=True, capture_output=True, text=True,
        )
    return local_path


def _collection_name(owner: str, repo: str) -> str:
    return f"{owner}__{repo}".lower().replace("-", "_")


def build_or_load_index(owner: str, repo: str, repo_path: Path) -> VectorStoreIndex:
    """
    Returns a VectorStoreIndex for this repo. Reuses a persisted ChromaDB
    collection if one already exists; otherwise indexes the codebase from
    scratch. Re-run after pulling new commits to pick up changes.
    """
    chroma_client = chromadb.PersistentClient(path=str(config.CHROMA_PERSIST_DIR))
    collection = chroma_client.get_or_create_collection(_collection_name(owner, repo))
    vector_store = ChromaVectorStore(chroma_collection=collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    if collection.count() > 0:
        return VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)

    documents = _load_code_documents(repo_path)
    return VectorStoreIndex.from_documents(documents, storage_context=storage_context)


def _load_code_documents(repo_path: Path):
    reader = SimpleDirectoryReader(
        input_dir=str(repo_path),
        recursive=True,
        filename_as_id=True,
        required_exts=list(config.CODE_EXTENSIONS),
        exclude=[f"**/{d}/**" for d in config.IGNORE_DIR_NAMES],
        file_metadata=lambda fp: {"file_path": str(Path(fp).relative_to(repo_path))},
    )
    return reader.load_data()


def get_relevant_context(index: VectorStoreIndex, query: str, top_k: int = config.TOP_K_CONTEXT) -> str:
    """Retrieves the top-k most relevant codebase chunks for a given diff/file."""
    retriever = index.as_retriever(similarity_top_k=top_k)
    nodes = retriever.retrieve(query)
    if not nodes:
        return ""
    blocks = []
    for node in nodes:
        src = node.metadata.get("file_path", "unknown")
        blocks.append(f"--- from {src} ---\n{node.get_content()[:600]}")
    return "\n\n".join(blocks)
