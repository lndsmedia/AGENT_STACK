# Retrieval (knowledge base)

AgentStack ships a local retrieval layer built on **BGE-M3 embeddings** and a
**ChromaDB** vector store. It runs entirely on disk and never makes
network calls.

The retrieval slot is always loaded; see
[architecture](architecture.md#memory-management) for why. This document
covers how to put things in, how to search, and where the data lives.

## Ingesting files

The `/ingest` command extracts text from a file or directory, chunks it,
embeds each chunk, and stores it in the active collection.

```
> /ingest path/to/file_or_dir [--collection name] [--tag key=value ...]
```

Examples:

```
/ingest ~/Documents/papers/attention.pdf
/ingest ~/code/myrepo --collection myrepo
/ingest notes/ --tag project=agentstack --tag year=2026
```

Output:

```
[ingest] scanning notes/ ...
[ingest] found 14 candidate files
[ingest] skipped 2 (unsupported extension)
[ingest] extracted 12 files, 41,228 chars total
[ingest] chunked into 38 pieces (1500 chars / 200 overlap)
[ingest] embedded with bge-m3 in 4.1s
[ingest] stored in collection `default`
```

### Supported extensions

| Format         | Extensions                              |
| -------------- | --------------------------------------- |
| Plain text     | `.txt`, `.md`, `.rst`, `.org`           |
| Code           | `.py`, `.js`, `.ts`, `.go`, `.rs`, `.java`, `.c`, `.cpp`, `.h`, `.hpp`, `.cs`, `.rb`, `.php`, `.swift`, `.kt`, `.sh` |
| Documents      | `.pdf`, `.html`, `.htm`, `.docx`        |
| Data           | `.json`, `.yaml`, `.yml`, `.toml`, `.csv` (header + sample) |
| Notebooks      | `.ipynb` (cells, no outputs)            |

Unsupported files are skipped with a one-line note. The supported list
is configurable in `agentstack.config.yaml`:

```yaml
retrieval:
  extensions:
    - .py
    - .md
    # ... custom list
```

## Chunking parameters

Chunking is a single-pass sliding window:

- **Chunk size:** 1500 characters.
- **Overlap:** 200 characters.
- **Boundary heuristics:** prefer to split on the nearest paragraph break
  (`\n\n`), then sentence end, then word boundary, then hard cut.

Both numbers are tunable, but 1500/200 is a reasonable default that
matches what BGE-M3 was trained on:

```yaml
retrieval:
  chunk_chars: 1500
  chunk_overlap_chars: 200
```

Code files use the same chunker but with a smaller default chunk
(`1000/200`), because code is denser than prose.

## Adding inline snippets

`/add` stores a single piece of text without going through a file. Handy
for one-off notes:

```
> /add "AgentStack v0.3 ships May 2026 with the plugin loader."
[add] stored 1 chunk in collection `default` (id 0c8a2e)
```

```
> /add --collection myrepo --tag kind=decision \
       "We chose chromadb over qdrant for fewer moving parts."
[add] stored 1 chunk in collection `myrepo`
```

## Searching and listing

### `/knowledge search <query>`

Manual search. Returns the top-k chunks by cosine similarity.

```
> /knowledge search "scaled dot product"
1. attention-is-all-you-need.pdf:p2    (score 0.81)
   "We call our particular attention 'Scaled Dot-Product Attention'..."
2. attention-is-all-you-need.pdf:p3    (score 0.76)
   "We compute the dot products of the query with all keys..."
3. notes/transformer.md                 (score 0.55)
   "Recall that scaled dot product attention divides by sqrt(d_k)..."
```

### `/knowledge list`

Show the sources in the active collection.

```
> /knowledge list
COLLECTION default (39 chunks across 13 sources)
  attention-is-all-you-need.pdf     (21 chunks, ingested 2026-05-12)
  notes/transformer.md              (4 chunks,  ingested 2026-05-12)
  notes/positional-encoding.md      (3 chunks,  ingested 2026-05-12)
  ...
```

### `/knowledge collections`

Show all collections and their sizes.

### Automatic retrieval

Most of the time you don't search by hand. When the router lands on
`brain` (or chains use `deep_explain`), the orchestrator runs a top-k
retrieval against the active collection in the background and adds the
top results to the model's context. The TUI shows which sources were
used at the top of the response.

You can pin the collection per session:

```
> /collection myrepo
collection: myrepo

> what does the router do when confidence is low?
[retrieval] top 3 from `myrepo`: src/router.py, docs/architecture.md, ...
```

## Where the store lives on disk

ChromaDB persists to:

```
${AGENTSTACK_LOG_DIR}/../knowledge/
```

With the default `AGENTSTACK_LOG_DIR=~/.agentstack/logs`, that resolves to
`~/.agentstack/knowledge/`. The directory contains:

```
~/.agentstack/knowledge/
  chroma.sqlite3           # collection metadata + small index
  <uuid>/                  # per-collection vector data
  <uuid>/data_level0.bin
  <uuid>/header.bin
```

Override with `AGENTSTACK_KNOWLEDGE_DIR`:

```bash
export AGENTSTACK_KNOWLEDGE_DIR="$HOME/data/agentstack-kb"
```

The store is self-contained: copy the directory to back it up or move
it to another machine.

## Re-ingesting and deleting

Files re-ingest by **path**: re-running `/ingest` on the same file
replaces its previous chunks atomically. Renaming a file and then
ingesting it creates a new entry; the old chunks stay until you remove
them explicitly:

```
> /knowledge forget old/path/file.md
[knowledge] removed 4 chunks from collection `default`
```

Or wipe a whole collection:

```
> /knowledge drop myrepo
[knowledge] dropped collection `myrepo` (39 chunks)
```

## Embeddings choice

BGE-M3 (`BAAI/bge-m3`) is the default because:

- It is small (~1.5 GB).
- It is multilingual and competitive with much larger models.
- It is freely licensed.

You can swap it in the retrieval slot the same way as any other model:

```yaml
models:
  retrieval: BAAI/bge-small-en-v1.5    # smaller, English-only
```

When you change the embedding model, **the existing store is no longer
valid** for that model's queries. The orchestrator detects the mismatch
at startup and refuses to query until you either revert or drop the
collection. This avoids silently mixing vectors from different spaces.

## Performance notes

- BGE-M3 embeds about 200 chunks/second on M2 Pro, 50/s on a midrange
  CPU.
- Query latency on collections up to ~1M chunks stays under 100 ms.
- The store grows roughly linearly: ~5 KB per chunk including the
  vector.

If you start nearing those limits, you probably want to split into
multiple collections by topic rather than tune the store.

## Sample ingest pipeline

A typical day-one workflow:

```
> /ingest ~/code/myrepo --collection myrepo
> /collection myrepo
> in this codebase, where do we handle backend auto-detection?
[retrieval] top 5 from `myrepo`: src/backends/__init__.py, docs/backends.md, ...
[brain]    The auto-detection logic lives in src/backends/__init__.py,
           in `pick_backend()`. It probes MLX first, then Ollama, ...
```

See [architecture](architecture.md#the-router) for how retrieval feeds
into routing decisions.
