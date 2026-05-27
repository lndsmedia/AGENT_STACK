"""
05_custom_plugin.py — Build and register a custom plugin.

Plugins extend AgentStack with new tools, slash commands, or even alternate
models. The contract is simple:

    class MyPlugin(Plugin):
        def register(self, hub: PluginHub) -> None:
            hub.register_tool("my_tool", my_callable)

This example defines a `WordCountPlugin` that exposes a `word_count` tool,
registers it manually with a fresh `PluginHub`, then shows how the
orchestrator's hub looks after registration.

In production you wouldn't register manually — drop the plugin file in
`~/.agentstack/plugins/` and AgentStack picks it up automatically, or ship it
as a package with an entry point:

    [project.entry-points."agentstack.plugins"]
    word_count = "my_package.plugins:WordCountPlugin"

Run from the repository root:

    python examples/05_custom_plugin.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from src.plugins import Plugin, PluginHub
except ImportError as exc:  # pragma: no cover - defensive
    raise SystemExit(
        f"Could not import AgentStack plugin API: {exc}\n" "Install with: pip install -e ."
    ) from exc

from src.orchestrator import Orchestrator


class WordCountPlugin(Plugin):
    """A trivial plugin that counts words in a string.

    Plugins are discovered by the hub at startup and may register tools,
    commands, prompts, or model providers. Here we only register a tool.
    """

    name = "word_count"
    version = "1.0.0"
    description = "Counts whitespace-separated tokens in a string."

    def register(self, hub: PluginHub) -> None:
        # `hub.register_tool` is the canonical way to add a callable tool.
        # The signature: register_tool(name: str, fn: Callable, *,
        #                              description: str = "")
        hub.register_tool(
            "word_count",
            self._word_count,
            description=self.description,
        )

    @staticmethod
    def _word_count(text: str) -> int:
        """The tool implementation. Must be picklable and side-effect free."""
        return len(text.split())


def main() -> None:
    # --- Manual registration on a standalone hub --------------------------
    # Useful for unit tests or when you want to inspect a plugin in isolation.
    hub = PluginHub()
    plugin = WordCountPlugin()
    plugin.register(hub)

    print("Standalone hub after registering WordCountPlugin:")
    print(f"  Tools: {list(hub.tools.keys())}")
    print("  Calling word_count('hello world from agentstack'):")
    print(f"    -> {hub.tools['word_count']('hello world from agentstack')}")
    print()

    # --- Register on the orchestrator's hub -------------------------------
    # Inside the orchestrator the hub is wired into the router, so any tool
    # registered here becomes callable by the model itself.
    orchestrator = Orchestrator()
    plugin.register(orchestrator.hub)

    print("Orchestrator hub after registering WordCountPlugin:")
    for name in orchestrator.hub.tools:
        print(f"  - {name}")

    orchestrator.shutdown()


if __name__ == "__main__":
    main()
