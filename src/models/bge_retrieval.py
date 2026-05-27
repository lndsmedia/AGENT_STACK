"""
BGE-M3 — Embeddings and Retrieval (RAG).

Uses sentence-transformers for BGE-M3 embeddings and ChromaDB as
the local vector store. This is the core of the retrieval pipeline.

Memory footprint: ~2GB (lightweight, can stay loaded alongside other models).

Falls back to placeholder mode if dependencies aren't installed.
"""

import os
import uuid

from src.models.base import BaseModel
from src.config import DATA_DIR
from src.logger import log_event

# Model config
MODEL_ID = "BAAI/bge-m3"
MEMORY_ESTIMATE_GB = 2.0
CHROMA_COLLECTION = "knowledge_store"
CHROMA_DIR = os.path.join(DATA_DIR, "chromadb")


class BGERetrieval(BaseModel):
    """Retrieval model using BGE-M3 embeddings + ChromaDB vector store."""

    def __init__(self):
        super().__init__(
            name="BGE-M3 Embeddings",
            model_id=MODEL_ID,
            role="retrieval",
        )
        self._embed_model = None
        self._chroma_client = None
        self._collection = None

    def load(self):
        """Load BGE-M3 and initialize ChromaDB."""
        try:
            from sentence_transformers import SentenceTransformer
            import chromadb

            log_event("model_load", f"Loading {self.name} from {MODEL_ID}...")

            self._embed_model = SentenceTransformer(MODEL_ID)

            os.makedirs(CHROMA_DIR, exist_ok=True)
            self._chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
            self._collection = self._chroma_client.get_or_create_collection(
                name=CHROMA_COLLECTION,
                metadata={"hnsw:space": "cosine"},
            )

            self.is_loaded = True
            self.placeholder_mode = False

            doc_count = self._collection.count()
            log_event(
                "model_load",
                f"{self.name} loaded (real mode). Vector store has {doc_count} documents.",
            )

        except ImportError as e:
            log_event("model_load", f"Dependencies missing ({e}) — {self.name} in placeholder mode")
            self.is_loaded = True
            self.placeholder_mode = True
            self._init_placeholder_store()

        except Exception as e:
            log_event("error", f"Failed to load {self.name}: {e}")
            self.is_loaded = True
            self.placeholder_mode = True
            self._init_placeholder_store()

    def unload(self):
        """Unload model and free memory."""
        self._embed_model = None
        self._chroma_client = None
        self._collection = None
        super().unload()

    def _init_placeholder_store(self):
        """Initialize the fallback in-memory store."""
        self._placeholder_store = [
            {"content": "The system uses MLX for local model inference on Apple Silicon.", "source": "system-docs"},
            {"content": "GLM-4-32B is the brain/orchestrator. Qwen3.6-35B-A3B handles code and file tasks.", "source": "architecture"},
            {"content": "All interactions are logged as structured JSON for future training.", "source": "logging-spec"},
        ]

    def _embed(self, texts: list[str]) -> list:
        return self._embed_model.encode(texts, normalize_embeddings=True).tolist()

    def run(self, user_input: str, context: str = "", mode: str = "auto") -> str:
        # mode accepted for interface consistency — retrieval behavior is not mode-modified
        if not self.is_loaded:
            self.load()
        if self.placeholder_mode:
            return self._placeholder_search(user_input)
        return self._real_search(user_input)

    def _real_search(self, query: str, n_results: int = 5) -> str:
        query_embedding = self._embed([query])

        doc_count = self._collection.count()
        if doc_count == 0:
            return "Knowledge store is empty. Add documents with /store <text> or the add_document() API."

        results = self._collection.query(
            query_embeddings=query_embedding,
            n_results=min(n_results, doc_count),
        )

        if not results["documents"] or not results["documents"][0]:
            return "No relevant documents found in the knowledge store."

        parts = [f"Retrieved {len(results['documents'][0])} results:\n"]
        for i, (doc, meta, dist) in enumerate(
            zip(results["documents"][0], results["metadatas"][0], results["distances"][0]), 1
        ):
            source = meta.get("source", "unknown")
            score = 1 - dist
            parts.append(f"  [{i}] (score: {score:.3f}, source: {source})")
            parts.append(f"      {doc[:300]}")
            parts.append("")

        return "\n".join(parts)

    def _placeholder_search(self, query: str) -> str:
        text = query.lower()
        results = [
            item for item in self._placeholder_store
            if any(word in item["content"].lower() for word in text.split())
        ]
        if not results:
            results = [self._placeholder_store[0]]

        parts = ["[Retrieval — Placeholder Mode]", f"Query: {query}", ""]
        for i, r in enumerate(results, 1):
            parts.append(f"  [{i}] ({r['source']}) {r['content']}")
        parts.append(
            "\nReal retrieval requires sentence-transformers + chromadb. Install with:"
        )
        parts.append("    pip install agentstack[rag]")
        parts.append("  or:")
        parts.append("    pip install sentence-transformers chromadb")
        return "\n".join(parts)

    def add_document(self, content: str, source: str = "user", doc_id: str = None):
        if not self.is_loaded:
            self.load()
        if self.placeholder_mode:
            self._placeholder_store.append({"content": content, "source": source})
            return
        if doc_id is None:
            doc_id = str(uuid.uuid4())
        embedding = self._embed([content])
        self._collection.add(
            ids=[doc_id],
            documents=[content],
            embeddings=embedding,
            metadatas=[{"source": source}],
        )
        log_event("retrieval", f"Added document (source: {source}, id: {doc_id})")

    def add_documents_batch(self, documents: list, source: str = "batch"):
        if not self.is_loaded:
            self.load()
        if self.placeholder_mode:
            for doc in documents:
                self._placeholder_store.append({"content": doc, "source": source})
            return
        ids = [str(uuid.uuid4()) for _ in documents]
        embeddings = self._embed(documents)
        metadatas = [{"source": source} for _ in documents]
        self._collection.add(
            ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas,
        )
        log_event("retrieval", f"Added {len(documents)} documents (source: {source})")

    def get_store_count(self) -> int:
        if self.placeholder_mode:
            return len(self._placeholder_store)
        if self._collection:
            return self._collection.count()
        return 0

    def get_sources(self) -> dict:
        """
        Return {source: chunk_count} for every source in the knowledge base.

        Fetches only metadata (no document content) so it's fast even for
        large stores. Results are sorted by chunk count, descending.

        Returns an empty dict if placeholder mode or the store is empty.
        """
        from collections import Counter

        if self.placeholder_mode:
            c = Counter(item["source"] for item in self._placeholder_store)
            return dict(c.most_common())

        if not self._collection or self._collection.count() == 0:
            return {}

        result = self._collection.get(include=["metadatas"])
        if not result or not result.get("metadatas"):
            return {}

        c = Counter(m.get("source", "unknown") for m in result["metadatas"])
        return dict(c.most_common())

    def get_memory_estimate_gb(self) -> float:
        return MEMORY_ESTIMATE_GB
