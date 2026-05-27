"""
Tests for src/ingest.py — file chunking and ingestion into the retrieval model.

We don't load BGE-M3 here; instead we stub the retrieval model with a Mock
that records calls to add_documents_batch.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from src.ingest import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    chunk_text,
    ingest_file,
)

# ─── chunk_text ──────────────────────────────────────────────────────────────


class TestChunkText:
    def test_short_text_returns_single_chunk(self):
        chunks = chunk_text("This is a short note.")
        assert chunks == ["This is a short note."]

    def test_empty_text_returns_empty_list(self):
        assert chunk_text("") == []
        assert chunk_text("   \n\n  ") == []

    def test_long_text_splits_into_multiple_chunks(self):
        # Build text that is comfortably larger than CHUNK_SIZE,
        # with paragraph breaks so the splitter has natural boundaries.
        paragraph = ("word " * 80).strip()
        long_text = "\n\n".join([paragraph] * 10)
        assert len(long_text) > CHUNK_SIZE

        chunks = chunk_text(long_text)
        assert len(chunks) > 1
        # No chunk should massively exceed chunk_size (some grace for boundaries).
        for c in chunks:
            assert len(c) <= CHUNK_SIZE + CHUNK_OVERLAP

    def test_chunks_have_overlap_for_long_text(self):
        # When the splitter has no clear break point, consecutive chunks
        # should share some content (CHUNK_OVERLAP characters).
        # Use random-looking text with no paragraph breaks to force hard cuts.
        text = "abcdefghij" * 400  # 4000 chars, no breaks
        chunks = chunk_text(text, chunk_size=500, overlap=100)
        assert len(chunks) >= 2
        # The tail of chunk[i] should appear at the head of chunk[i+1]
        # at least sometimes.
        overlap_found = False
        for i in range(len(chunks) - 1):
            tail = chunks[i][-50:]
            if tail in chunks[i + 1]:
                overlap_found = True
                break
        assert overlap_found, "Expected overlap between consecutive chunks"


# ─── ingest_file ─────────────────────────────────────────────────────────────


class TestIngestFile:
    def test_ingest_md_file_calls_add_documents_batch(self, tmp_path):
        md_file = tmp_path / "note.md"
        md_file.write_text("# Title\n\nThis is a tiny markdown note.", encoding="utf-8")

        retrieval = MagicMock()
        result = ingest_file(str(md_file), retrieval)

        assert result["skipped"] is False
        assert result["chunks"] >= 1
        assert result["error"] == ""
        retrieval.add_documents_batch.assert_called_once()

        # Inspect the call: first positional arg is the list of chunks.
        call_args = retrieval.add_documents_batch.call_args
        chunks_arg = call_args.args[0] if call_args.args else call_args.kwargs.get("documents", [])
        assert isinstance(chunks_arg, list)
        assert len(chunks_arg) == result["chunks"]
        # The single chunk should contain the file content.
        assert any("markdown note" in c for c in chunks_arg)

    def test_ingest_unsupported_extension_is_skipped(self, tmp_path):
        binary_file = tmp_path / "image.png"
        binary_file.write_bytes(b"\x89PNG\r\n")  # PNG magic number

        retrieval = MagicMock()
        result = ingest_file(str(binary_file), retrieval)

        assert result["skipped"] is True
        assert "Unsupported" in result["error"]
        retrieval.add_documents_batch.assert_not_called()

    def test_ingest_empty_file_is_skipped(self, tmp_path):
        empty = tmp_path / "blank.txt"
        empty.write_text("", encoding="utf-8")

        retrieval = MagicMock()
        result = ingest_file(str(empty), retrieval)

        assert result["skipped"] is True
        assert "Empty" in result["error"]
        retrieval.add_documents_batch.assert_not_called()
