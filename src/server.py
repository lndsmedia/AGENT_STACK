"""
Optional HTTP API server for AgentStack.

Exposes the orchestrator over HTTP so users can integrate AgentStack with other
tools (n8n, scripts, web apps, etc.). This module is OPTIONAL and only
fully functional when the user installs the `server` extra:

    pip install agentstack[server]

Importing this module is always safe — if FastAPI / Uvicorn / Pydantic are
not installed, the module exposes a minimal `run()` shim that raises a
clear ImportError when invoked, and `_HAS_FASTAPI = False`. This lets
`src.cli` import the module unconditionally and decide at runtime whether
to dispatch into it.

Security defaults:
  * Bind to 127.0.0.1 (loopback) by default. Set `--host 0.0.0.0` only if
    you explicitly want to expose the server on your LAN/internet.
  * If AGENTSTACK_API_TOKEN is set, every /v1/* endpoint requires a
    `Authorization: Bearer <token>` header. If unset, auth is disabled
    and a warning is logged on startup so the operator knows.
  * CORS defaults to "*" with a warning logged. Restrict via
    AGENTSTACK_CORS_ORIGINS (comma-separated list of origins).
"""

from __future__ import annotations

import logging
import os

logger = logging.getLogger("agentstack.server")

# ─── Optional dependency guard ──────────────────────────────────────────────
# Wrap the imports so a user who hasn't installed agentstack[server] can still
# `import src.server` (e.g. from the CLI). If imports fail, we fall back to
# a no-op `run()` that explains how to install.
try:
    import uvicorn
    from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel, Field

    _HAS_FASTAPI = True
except ImportError as _import_err:  # pragma: no cover - exercised in tests
    _HAS_FASTAPI = False
    _IMPORT_ERROR = _import_err

    def run(
        host: str = "127.0.0.1",  # noqa: ARG001
        port: int = 8000,  # noqa: ARG001
        reload: bool = False,  # noqa: ARG001
    ) -> None:
        """
        Stub entry point shown when the `server` extra is not installed.

        Raises ImportError with installation instructions so callers (e.g. the
        CLI) can surface a friendly error to the user.
        """
        raise ImportError(
            "AgentStack HTTP API server dependencies are not installed.\n"
            "Install with: pip install agentstack[server]\n"
            f"(Underlying error: {_IMPORT_ERROR})"
        )

else:
    # ─── Pydantic request / response schemas ────────────────────────────────

    class ProcessRequest(BaseModel):
        input: str = Field(..., description="The user input / prompt to route.")
        mode: str = Field("auto", description="Agent mode: auto | ask | plan | build")

    class ChainRequest(BaseModel):
        chain: str = Field(..., description="Name of the chain to run (see /v1/status).")
        input: str = Field(..., description="The user input fed into the chain.")
        mode: str = Field("auto", description="Agent mode: auto | ask | plan | build")

    class IngestRequest(BaseModel):
        path: str = Field(..., description="Path to a file or directory to ingest.")
        recursive: bool = Field(False, description="Recurse into subdirectories.")

    class KnowledgeRequest(BaseModel):
        query: str | None = Field(
            None,
            description="Search query. If omitted, returns the list of ingested sources.",
        )

    class ProcessResponse(BaseModel):
        task_type: str
        model_used: str
        response: str
        success: bool
        confidence: float | None = None
        ambiguous: bool | None = None
        route_reason: str | None = None
        fallback_used: bool | None = None
        chain_steps: list | None = None

    # ─── App factory & lifecycle ────────────────────────────────────────────

    app = FastAPI(
        title="AgentStack HTTP API",
        version="0.3.0",
        description=(
            "HTTP interface to the AgentStack local AI orchestrator. " "All routes are under /v1/."
        ),
    )

    # CORS: default permissive with a warning, restrict via env var.
    _cors_env = os.environ.get("AGENTSTACK_CORS_ORIGINS", "").strip()
    if _cors_env:
        _origins = [o.strip() for o in _cors_env.split(",") if o.strip()]
        logger.info("CORS restricted to: %s", _origins)
    else:
        _origins = ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ─── Auth dependency ────────────────────────────────────────────────────

    def _require_auth(authorization: str | None = Header(default=None)) -> None:
        """
        Verify the `Authorization: Bearer <token>` header against AGENTSTACK_API_TOKEN.

        Behavior:
          * If AGENTSTACK_API_TOKEN is unset/empty → auth disabled (a warning is
            logged once at startup; see the startup hook below).
          * If set → header is required and must match exactly.
        """
        expected = os.environ.get("AGENTSTACK_API_TOKEN", "").strip()
        if not expected:
            return  # Auth disabled — startup hook already warned.

        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(
                status_code=401,
                detail="Missing or malformed Authorization header. Expected: Bearer <token>",
            )

        token = authorization.split(" ", 1)[1].strip()
        if token != expected:
            raise HTTPException(status_code=401, detail="Invalid API token.")

    # ─── Startup / shutdown ─────────────────────────────────────────────────

    @app.on_event("startup")
    async def _startup() -> None:
        # Warn about CORS being open
        if _origins == ["*"]:
            logger.warning(
                "CORS is set to '*' (allow-all). For production, restrict via "
                "AGENTSTACK_CORS_ORIGINS=https://your-frontend.example.com"
            )

        # Warn about disabled auth
        if not os.environ.get("AGENTSTACK_API_TOKEN", "").strip():
            logger.warning(
                "AGENTSTACK_API_TOKEN is not set — the HTTP API is UNAUTHENTICATED. "
                "Anyone with network access to this server can use it. "
                "Set AGENTSTACK_API_TOKEN=<a-strong-secret> to require Bearer auth."
            )

        # Construct a single orchestrator and store on app state.
        from src.orchestrator import Orchestrator

        app.state.orchestrator = Orchestrator()
        logger.info("AgentStack orchestrator initialized; ready to serve requests.")

    @app.on_event("shutdown")
    async def _shutdown() -> None:
        orch = getattr(app.state, "orchestrator", None)
        if orch is not None:
            try:
                orch.shutdown()
            except Exception as e:  # pragma: no cover - defensive
                logger.error("Error during orchestrator shutdown: %s", e)

    # ─── Helpers ────────────────────────────────────────────────────────────

    def _get_orchestrator(request: Request):
        orch = getattr(request.app.state, "orchestrator", None)
        if orch is None:
            raise HTTPException(
                status_code=503,
                detail="Orchestrator not initialized yet. Try again in a moment.",
            )
        return orch

    def _to_process_response(result: dict) -> ProcessResponse:
        """Coerce an orchestrator result dict into the response schema."""
        return ProcessResponse(
            task_type=result.get("task_type", "unknown"),
            model_used=result.get("model_used", "unknown"),
            response=result.get("response", ""),
            success=bool(result.get("success", False)),
            confidence=result.get("confidence"),
            ambiguous=result.get("ambiguous"),
            route_reason=result.get("route_reason"),
            fallback_used=result.get("fallback_used"),
            chain_steps=result.get("chain_steps"),
        )

    # ─── Routes ─────────────────────────────────────────────────────────────

    @app.get("/v1/health")
    async def health() -> dict:
        """Liveness probe — does not require auth."""
        return {"status": "ok", "version": "0.3.0"}

    @app.post("/v1/process", response_model=ProcessResponse, dependencies=[Depends(_require_auth)])
    async def process(payload: ProcessRequest, request: Request) -> ProcessResponse:
        orch = _get_orchestrator(request)
        result = orch.process(payload.input, mode=payload.mode)
        return _to_process_response(result)

    @app.post("/v1/chain", response_model=ProcessResponse, dependencies=[Depends(_require_auth)])
    async def chain(payload: ChainRequest, request: Request) -> ProcessResponse:
        orch = _get_orchestrator(request)
        result = orch.run_chain(payload.chain, payload.input, mode=payload.mode)
        return _to_process_response(result)

    @app.get("/v1/status", dependencies=[Depends(_require_auth)])
    async def status(request: Request) -> dict:
        orch = _get_orchestrator(request)
        return {
            "models": orch.get_status(),
            "memory_usage_gb": orch.get_memory_usage(),
            "available_chains": orch.get_available_chains(),
        }

    @app.get("/v1/models", dependencies=[Depends(_require_auth)])
    async def models(request: Request) -> dict:
        """
        List models with their loaded/placeholder/real flags. The orchestrator
        already tracks this on each model instance; we just project it.
        """
        orch = _get_orchestrator(request)
        raw = orch.get_status()
        out = []
        for key, info in raw.items():
            out.append(
                {
                    "key": key,
                    "name": info.get("name"),
                    "role": info.get("role"),
                    "loaded": info.get("loaded", False),
                    "placeholder": info.get("placeholder", False),
                    "real": not info.get("placeholder", False),
                    "memory_gb": info.get("memory_gb", 0.0),
                    "load_error": info.get("load_error", ""),
                }
            )
        return {"models": out}

    @app.post("/v1/ingest", dependencies=[Depends(_require_auth)])
    async def ingest(payload: IngestRequest, request: Request) -> dict:
        """
        Ingest a file or directory into the BGE retrieval store.

        Path expansion (~) is handled by ingest_file/ingest_directory.
        """
        orch = _get_orchestrator(request)
        retrieval = orch.models.get("retrieval")
        if retrieval is None:
            raise HTTPException(status_code=503, detail="Retrieval model is not available.")

        # Make sure the model is loaded so chunk-storage works.
        if not retrieval.is_loaded:
            retrieval.load()

        from src.ingest import ingest_directory, ingest_file

        expanded = os.path.expanduser(payload.path)
        if not os.path.exists(expanded):
            raise HTTPException(status_code=404, detail=f"Path not found: {payload.path}")

        if os.path.isdir(expanded):
            result = ingest_directory(payload.path, retrieval, recursive=payload.recursive)
            return {"kind": "directory", **result}

        result = ingest_file(payload.path, retrieval)
        return {"kind": "file", **result}

    @app.get("/v1/knowledge", dependencies=[Depends(_require_auth)])
    async def knowledge(
        request: Request,
        query: str | None = Query(None, description="Search query; omit to list sources."),
    ) -> dict:
        """
        If `query` is provided, run a retrieval search.
        Otherwise return the catalog of ingested sources.
        """
        orch = _get_orchestrator(request)
        retrieval = orch.models.get("retrieval")
        if retrieval is None:
            raise HTTPException(status_code=503, detail="Retrieval model is not available.")

        if not retrieval.is_loaded:
            retrieval.load()

        if not query:
            return {
                "sources": retrieval.get_sources(),
                "total_chunks": retrieval.get_store_count(),
            }

        return {
            "query": query,
            "results": retrieval.run(query),
        }

    # ─── Public entry point ─────────────────────────────────────────────────

    def run(host: str = "127.0.0.1", port: int = 8000, reload: bool = False) -> None:
        """
        Launch the FastAPI server with Uvicorn.

        Defaults to binding 127.0.0.1 (loopback only) for safety. To expose the
        server on a LAN/internet, pass --host 0.0.0.0 from the CLI and make
        sure AGENTSTACK_API_TOKEN is set.
        """
        uvicorn.run("src.server:app", host=host, port=port, reload=reload)
