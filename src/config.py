"""
Configuration for AgentStack.

All system-wide settings, model definitions, and constants live here.

The default model footprint is sized for a 64 GB Apple Silicon Mac, but
AgentStack runs on any system with a working backend (MLX, Ollama, or any
OpenAI-compatible endpoint). Override defaults via environment variables
or by editing this file.
"""

import os

# ─── Paths ───────────────────────────────────────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

# ─── File Tool Workspace ─────────────────────────────────────────────────────
# Root directory the AI is allowed to read, write, move, and delete files in.
# Default: a dedicated ~/agentstack-workspace directory — the agent is sandboxed and
# does NOT have access to your whole home by default. This is opt-in to broaden.
#
# To widen access (e.g., to your entire home directory), either:
#   1. Set the AGENTSTACK_WORKSPACE environment variable:
#        export AGENTSTACK_WORKSPACE="$HOME"        (macOS / Linux)
#        $env:AGENTSTACK_WORKSPACE = $HOME          (Windows PowerShell)
#   2. Or edit this file directly:
#        FILE_WORKSPACE_ROOT = os.path.expanduser("~")
#
# To narrow further (e.g., a single project folder):
#   export AGENTSTACK_WORKSPACE="$HOME/Desktop/my-project"
FILE_WORKSPACE_ROOT = os.environ.get(
    "AGENTSTACK_WORKSPACE",
    os.path.expanduser("~/agentstack-workspace"),
)

# ─── File Ingestion Settings ─────────────────────────────────────────────────
# File extensions allowed for ingest into the knowledge base / retrieval store.
# Kept conservative: text-like formats only. Binary blobs, executables, and
# archive formats are excluded by default.
ALLOWED_EXTENSIONS_FOR_INGEST = [
    ".txt",
    ".md",
    ".markdown",
    ".rst",
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".html",
    ".css",
    ".scss",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".csv",
    ".tsv",
    ".log",
    ".pdf",  # parsed via text extraction
]

# Path components/prefixes always blocked from any file-tool operation,
# regardless of the configured workspace. file_tools.py builds the full
# per-OS list on top of this; this is the user-extendable allow-list.
BLOCKED_PATHS = []

# ─── Task Types ──────────────────────────────────────────────────────────────
TASK_TYPES = ["general", "code", "vision", "retrieval", "fallback"]

# ─── Model Definitions ──────────────────────────────────────────────────────
# Actual model IDs used for MLX loading. Each model file handles its own
# loading logic — these are here for reference and documentation.

MODELS = {
    "brain": {
        "name": "GLM-4-32B-0414",
        "model_id": "mlx-community/GLM-4-32B-0414-4bit",
        "role": "orchestrator",
        "task_types": ["general"],
        "memory_gb": 18.0,
    },
    "coder": {
        "name": "Qwen3.6-35B-A3B",
        "model_id": "mlx-community/Qwen3.6-35B-A3B-4bit",
        "role": "coding_specialist",
        "task_types": ["code"],
        "memory_gb": 18.0,
    },
    "vision": {
        "name": "Qwen2.5-VL 3B Instruct",
        "model_id": "Qwen/Qwen2.5-VL-3B-Instruct",
        "role": "vision_specialist",
        "task_types": ["vision"],
        "memory_gb": 3.0,
    },
    "retrieval": {
        "name": "BGE-M3 Embeddings",
        "model_id": "BAAI/bge-m3",
        "role": "retrieval",
        "task_types": ["retrieval"],
        "memory_gb": 2.0,
    },
}

# ─── Router Settings ─────────────────────────────────────────────────────────
ROUTER_KEYWORDS = {
    "code": [
        "code",
        "function",
        "class",
        "bug",
        "debug",
        "script",
        "program",
        "python",
        "javascript",
        "html",
        "css",
        "api",
        "database",
        "sql",
        "refactor",
        "compile",
        "error",
        "syntax",
        "algorithm",
        "import",
        "variable",
        "loop",
        "array",
        "object",
        "method",
        "git",
        "deploy",
        "test",
        "unittest",
        "coding",
        "developer",
        "programming",
        # File & folder operations
        "file",
        "files",
        "folder",
        "directory",
        "create",
        "write",
        "edit",
        "modify",
        "build",
        "make",
        "move",
        "rename",
        "delete",
        "remove",
        "organize",
        "sort",
        "copy",
        "open folder",
        "list files",
        "desktop",
        "downloads",
        "documents",
    ],
    "vision": [
        "image",
        "screenshot",
        "photo",
        "picture",
        "visual",
        "ui",
        "layout",
        "design",
        "diagram",
        "chart",
        "graph",
        "icon",
        "color",
        "pixel",
        "render",
        "display",
        "look at",
        "see this",
        "analyze image",
        "what is in this",
    ],
    "retrieval": [
        "remember",
        "recall",
        "notes",
        "search",
        "look up",
        "previous",
        "history",
        "context",
        "document",
        "retrieve",
        "knowledge",
        "stored",
        "saved",
        "from my notes",
        "what did i say",
        "find in",
    ],
}

# ─── Logging Settings ────────────────────────────────────────────────────────
LOG_TO_FILE = True
LOG_TO_CONSOLE = True
LOG_FORMAT = "json"  # "json" or "text"

# ─── API Fallback Settings (V3) ──────────────────────────────────────────────
# When FALLBACK_ENABLED is True, the system will call a hosted API if a local
# model fails (exception or success=False after MAX_RETRIES attempts).
#
# FALLBACK_PROVIDER chooses the upstream:
#   "anthropic" — uses the Anthropic SDK with ANTHROPIC_API_KEY.
#   "openai"    — uses the OpenAI SDK with OPENAI_API_KEY (and optionally
#                 OPENAI_BASE_URL), so the fallback works with any
#                 OpenAI-compatible provider (OpenAI, Groq, Together,
#                 DeepSeek, Mistral, LM Studio, vLLM, llama.cpp, ...).
#
# Set the matching API key in the environment, e.g.:
#   export ANTHROPIC_API_KEY="sk-ant-..."
#   export OPENAI_API_KEY="sk-..." OPENAI_BASE_URL="https://api.groq.com/openai/v1"
# Or place either in a .env file in the project root.
#
FALLBACK_ENABLED = True
FALLBACK_PROVIDER = "anthropic"  # "anthropic" | "openai"
FALLBACK_MODEL = "claude-sonnet-4-6"  # Model to use for API fallback
FALLBACK_MAX_TOKENS = 2048  # Max tokens for fallback responses

# ─── System Settings ─────────────────────────────────────────────────────────
VERSION = "0.3.0"
SYSTEM_NAME = "AgentStack"
MAX_RETRIES = 2
