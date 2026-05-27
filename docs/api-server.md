# API server

AgentStack ships an optional HTTP server for use as a backend service. It
exposes the same engine the TUI and `agentstack-cli` use, over JSON. This page
documents the **planned** endpoints; check the version compatibility
table in the repo for what is live in your release.

## Install and run

```bash
pip install -e ".[server]"
agentstack-cli serve
```

This starts a uvicorn process listening on `http://127.0.0.1:8765` by
default. Override with:

```bash
agentstack-cli serve --host 0.0.0.0 --port 8780
```

Or via env:

```bash
AGENTSTACK_API_PORT=8780 agentstack-cli serve
```

## Authentication

Requests must include a bearer token from `AGENTSTACK_API_TOKEN`:

```bash
export AGENTSTACK_API_TOKEN="$(openssl rand -hex 32)"
agentstack-cli serve
```

```http
GET /v1/status
Authorization: Bearer <AGENTSTACK_API_TOKEN>
```

If `AGENTSTACK_API_TOKEN` is unset, the server refuses to start unless you pass
`--unsafe-no-auth` (intended only for tightly-firewalled internal use).

## Endpoints

### `POST /v1/process`

Run a single prompt through the orchestrator.

Request:

```json
{
  "prompt": "summarize the change history",
  "mode": "ask",
  "session_id": "s-001",
  "stream": false
}
```

Response:

```json
{
  "session_id": "s-001",
  "specialist": "brain",
  "confidence": 0.82,
  "content": "The recent changes ...",
  "tokens": {"prompt": 412, "completion": 137},
  "took_ms": 1840
}
```

If `stream: true`, the response is `text/event-stream` with one event per
chunk and a final `event: done` payload that carries the metadata
above.

### `POST /v1/chain`

Run a named chain.

Request:

```json
{
  "chain": "code_review",
  "args": {"file": "src/router.py"},
  "session_id": "s-001"
}
```

Response:

```json
{
  "session_id": "s-001",
  "chain": "code_review",
  "steps": [
    {"specialist": "coder", "took_ms": 940},
    {"specialist": "brain", "took_ms": 1310}
  ],
  "content": "...merged review..."
}
```

### `GET /v1/status`

Health, loaded models, and resource usage.

Response:

```json
{
  "ok": true,
  "version": "0.3.0",
  "backend": "mlx",
  "slots": {
    "brain":     {"model": "Qwen3-14B-Instruct-4bit", "loaded": true},
    "coder":     {"model": "Qwen2.5-Coder-14B-Instruct-4bit", "loaded": false},
    "vision":   {"model": "Qwen2.5-VL-7B-Instruct-4bit", "loaded": false},
    "retrieval": {"model": "bge-m3", "loaded": true}
  },
  "memory_gb": {"resident": 10.4, "budget": 24.0}
}
```

### `POST /v1/ingest`

Ingest a file or directory into the knowledge base.

Request:

```json
{
  "path": "/Users/me/code/myrepo",
  "collection": "myrepo",
  "tags": {"project": "agentstack"}
}
```

Response:

```json
{
  "ok": true,
  "collection": "myrepo",
  "sources": 14,
  "chunks": 318
}
```

### `GET /v1/knowledge`

List sources in a collection, or search.

```http
GET /v1/knowledge?collection=myrepo
GET /v1/knowledge?collection=myrepo&q=router%20confidence&k=5
```

Response (list):

```json
{
  "collection": "myrepo",
  "sources": [
    {"path": "src/router.py", "chunks": 4, "ingested": "2026-05-12T..."},
    ...
  ]
}
```

Response (search):

```json
{
  "results": [
    {"source": "src/router.py", "score": 0.81, "preview": "..."},
    ...
  ]
}
```

## Error model

All endpoints return errors as:

```json
{
  "error": {
    "code": "workspace_escape",
    "message": "path resolves outside AGENTSTACK_WORKSPACE",
    "details": {"path": "../etc/passwd"}
  }
}
```

HTTP status codes follow the obvious mapping (400 for input errors, 401
for missing/wrong token, 404 for missing collection, 503 for backend
unavailable).

## Versioning

The path prefix `/v1/` is part of the contract. Breaking changes will
arrive under `/v2/`. Non-breaking additions go into `/v1/`.

## See also

- [configuration](configuration.md) for `AGENTSTACK_API_TOKEN` and
  `AGENTSTACK_API_PORT`.
- [agent-modes](agent-modes.md) for the `mode` field's semantics.
- [retrieval](retrieval.md) for ingest details.
