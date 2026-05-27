"""
06_http_client.py — Talk to the AgentStack HTTP server using only stdlib.

This script demonstrates how to call a running AgentStack server from another
process — useful for IDE plugins, CI jobs, or other languages that can speak
HTTP. It uses `urllib` only, so it has zero third-party dependencies.

If `AGENTSTACK_API_TOKEN` is set, the request is authenticated. If the server
isn't running, you get a clear hint instead of a stack trace.

Start the server in another terminal:

    agentstack-cli serve --host 127.0.0.1 --port 8000

Then run:

    python examples/06_http_client.py
"""

import json
import os
import sys
import urllib.error
import urllib.request

# We don't actually import AgentStack here — this script is meant to mirror
# what an external client would look like. The sys.path tweak is still kept
# for consistency with the other examples.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


SERVER_URL = os.environ.get("AGENTSTACK_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")
API_TOKEN = os.environ.get("AGENTSTACK_API_TOKEN")


def call_process(prompt: str, mode: str = "auto") -> dict:
    """POST /v1/process with optional bearer auth.

    Returns the decoded JSON response. Raises RuntimeError on protocol errors.
    """
    payload = json.dumps({"input": prompt, "mode": mode}).encode("utf-8")
    req = urllib.request.Request(
        url=f"{SERVER_URL}/v1/process",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json"},
    )

    # Attach the bearer token if the user has one configured. The server
    # treats missing-token == "auth disabled" so it's safe to omit.
    if API_TOKEN:
        req.add_header("Authorization", f"Bearer {API_TOKEN}")

    try:
        # 30s is plenty for a typical local model on Apple Silicon.
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as e:
        # Server responded but rejected the request (auth, bad payload, etc.)
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} from server: {detail}") from e
    except (ConnectionError, urllib.error.URLError) as e:
        # Server isn't listening or DNS failed. Give the user a friendly hint.
        raise SystemExit(
            f"Could not reach AgentStack at {SERVER_URL}.\n"
            f"  Reason: {e}\n"
            "  Start the server with: agentstack-cli serve\n"
        ) from e


def main() -> None:
    print(f"Server : {SERVER_URL}")
    print(f"Auth   : {'bearer token' if API_TOKEN else '<none>'}\n")

    result = call_process(
        "Write a Python function that returns the nth Fibonacci number.",
        mode="auto",
    )
    print("=" * 72)
    print(f"Task type  : {result.get('task_type')}")
    print(f"Model used : {result.get('model_used')}")
    print(f"Success    : {result.get('success')}")
    print("=" * 72)
    print(result.get("response", "<no response>"))


if __name__ == "__main__":
    main()
