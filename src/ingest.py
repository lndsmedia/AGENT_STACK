"""
Document Ingestion Pipeline for the Local Agentic AI System.

Reads files from disk, splits them into overlapping chunks, and stores
them in the BGE-M3 / ChromaDB knowledge base for retrieval-augmented
generation. Once ingested, content is automatically searched and injected
into model prompts on relevant queries.

Supported file types:
    Text/docs:  .txt .md .rst .csv
    Code:       .py .js .ts .jsx .tsx .sh .bash .yaml .yml .toml .json
                .html .css .rs .go .java .c .cpp .h .rb .php .swift .kt

Directories: all supported files at the top level, or recursively with
the 'recursive' flag.

Usage via TUI:
    /ingest ~/path/to/file.txt
    /ingest ~/path/to/directory/
    /ingest ~/path/to/directory/ recursive
"""

from __future__ import annotations

import os
from typing import Any

# File types that contain meaningful text content for embedding
SUPPORTED_EXTENSIONS: set[str] = {
    # Documents / text
    ".txt",
    ".md",
    ".rst",
    ".csv",
    # Code
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".sh",
    ".bash",
    ".yaml",
    ".yml",
    ".toml",
    ".json",
    ".html",
    ".css",
    ".rs",
    ".go",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".rb",
    ".php",
    ".swift",
    ".kt",
}

# Chunking parameters — tuned for BGE-M3's 8192 token context
CHUNK_SIZE: int = 1500  # Characters per chunk (~300-400 tokens)
CHUNK_OVERLAP: int = 200  # Overlap between chunks to preserve context at boundaries

# File size limit — skip files larger than this
MAX_FILE_BYTES: int = 2_000_000  # 2 MB


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """
    Split text into overlapping chunks for embedding.

    Tries to break at paragraph boundaries for coherent chunks.
    Falls back to newlines, then sentence boundaries, then hard cuts.
    Short texts that fit in one chunk are returned as-is.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    start: int = 0

    while start < len(text):
        end: int = min(start + chunk_size, len(text))

        if end < len(text):
            midpoint: int = start + chunk_size // 2

            # Try paragraph break first
            pos: int = text.rfind("\n\n", midpoint, end)
            if pos != -1:
                end = pos
            else:
                # Try newline
                pos = text.rfind("\n", midpoint, end)
                if pos != -1:
                    end = pos
                else:
                    # Try sentence boundary
                    pos = text.rfind(". ", midpoint, end)
                    if pos != -1:
                        end = pos + 1  # Include the period

        chunk: str = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        # Next chunk starts with overlap to preserve boundary context
        start = max(end - overlap, start + 1)

    return chunks


def read_file_content(path: str) -> tuple[str, str]:
    """
    Read a file's text content, trying multiple encodings.

    Returns (content, error_message).
    error_message is "" on success; content is "" on failure.
    """
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            with open(path, encoding=encoding) as f:
                return f.read(), ""
        except UnicodeDecodeError:
            continue
        except Exception as e:
            return "", str(e)
    return "", "Could not decode with utf-8, utf-8-sig, or latin-1"


def _friendly_path(path: str) -> str:
    """Return ~/... style path for display."""
    home = os.path.expanduser("~")
    if path.startswith(home):
        return "~" + path[len(home) :]
    return path


# ─── Public API ───────────────────────────────────────────────────────────────


def ingest_file(file_path: str, retrieval_model: Any) -> dict[str, Any]:
    """
    Read a single file, chunk it, and store in the knowledge base.

    Returns a result dict:
        path:    Friendly display path
        chunks:  Number of chunks added (0 if skipped)
        skipped: True if the file was not ingested
        error:   Reason for skipping, or "" on success
    """
    expanded = os.path.expanduser(file_path.strip())
    friendly = _friendly_path(expanded)

    # Extension check
    _, ext = os.path.splitext(expanded)
    if ext.lower() not in SUPPORTED_EXTENSIONS:
        return {
            "path": friendly,
            "chunks": 0,
            "skipped": True,
            "error": f"Unsupported type '{ext}'",
        }

    # Size check
    try:
        if os.path.getsize(expanded) > MAX_FILE_BYTES:
            return {
                "path": friendly,
                "chunks": 0,
                "skipped": True,
                "error": "File too large (> 2MB)",
            }
    except OSError as e:
        return {"path": friendly, "chunks": 0, "skipped": True, "error": str(e)}

    # Read
    content, err = read_file_content(expanded)
    if err:
        return {"path": friendly, "chunks": 0, "skipped": True, "error": err}
    if not content.strip():
        return {"path": friendly, "chunks": 0, "skipped": True, "error": "Empty file"}

    # Chunk and store
    chunks = chunk_text(content)
    if not chunks:
        return {
            "path": friendly,
            "chunks": 0,
            "skipped": True,
            "error": "No content after chunking",
        }

    retrieval_model.add_documents_batch(chunks, source=friendly)
    return {"path": friendly, "chunks": len(chunks), "skipped": False, "error": ""}


def ingest_directory(
    dir_path: str, retrieval_model: Any, recursive: bool = False
) -> dict[str, Any]:
    """
    Ingest all supported files in a directory.

    Returns a summary dict:
        total_files:  Files found (supported types only)
        ingested:     Files successfully ingested
        skipped:      Files skipped (unsupported, empty, unreadable)
        total_chunks: Total chunks stored across all files
        results:      Per-file result dicts from ingest_file()
        error:        Top-level error string, or "" on success
    """
    expanded = os.path.expanduser(dir_path.strip())
    results: list[dict[str, Any]] = []

    try:
        if recursive:
            for root, dirs, files in os.walk(expanded):
                # Skip hidden dirs and common noise directories
                dirs[:] = sorted(
                    d
                    for d in dirs
                    if not d.startswith(".")
                    and d
                    not in (
                        "venv",
                        "__pycache__",
                        "node_modules",
                        ".git",
                        "dist",
                        "build",
                        ".cache",
                    )
                )
                for name in sorted(files):
                    if not name.startswith("."):
                        _, ext = os.path.splitext(name)
                        if ext.lower() in SUPPORTED_EXTENSIONS:
                            results.append(ingest_file(os.path.join(root, name), retrieval_model))
        else:
            for name in sorted(os.listdir(expanded)):
                if name.startswith("."):
                    continue
                full = os.path.join(expanded, name)
                if os.path.isfile(full):
                    _, ext = os.path.splitext(name)
                    if ext.lower() in SUPPORTED_EXTENSIONS:
                        results.append(ingest_file(full, retrieval_model))

    except PermissionError as e:
        return {
            "total_files": 0,
            "ingested": 0,
            "skipped": 0,
            "total_chunks": 0,
            "results": [],
            "error": f"Permission denied: {e}",
        }
    except Exception as e:
        return {
            "total_files": 0,
            "ingested": 0,
            "skipped": 0,
            "total_chunks": 0,
            "results": [],
            "error": str(e),
        }

    ingested = sum(1 for r in results if not r["skipped"])
    skipped = sum(1 for r in results if r["skipped"])

    return {
        "total_files": len(results),
        "ingested": ingested,
        "skipped": skipped,
        "total_chunks": sum(r["chunks"] for r in results),
        "results": results,
        "error": "",
    }
