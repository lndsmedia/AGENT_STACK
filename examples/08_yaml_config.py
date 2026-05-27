"""
08_yaml_config.py — Load `agentstack.config.yaml` and override at runtime.

Project-level config lives in `agentstack.config.yaml` at the repo root. The
config loader (src/config_loader.py) exposes:

    load_config(path: str | None = None) -> dict
    merged_config(overrides: dict | None = None) -> dict

`load_config` reads the YAML and returns it as a dict.
`merged_config` combines file values with environment variables and any
runtime overrides you pass in.

Run from the repository root:

    python examples/08_yaml_config.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from src.config_loader import load_config, merged_config
except ImportError as exc:  # pragma: no cover - defensive
    raise SystemExit(
        f"Could not import config loader: {exc}\n"
        "This example requires src/config_loader.py — make sure you're on a\n"
        "recent AgentStack version. Install with: pip install -e ."
    ) from exc


def main() -> None:
    # 1. Plain load: returns whatever is in the YAML file unchanged.
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "agentstack.config.yaml",
    )
    raw = load_config(config_path if os.path.exists(config_path) else None)
    print("Raw YAML config:")
    for key, value in raw.items():
        print(f"  {key}: {value!r}")
    print()

    # 2. Merged config: file + env vars + runtime overrides. Overrides win.
    overrides = {
        "default_mode": "plan",  # force planning mode for this session
        "server": {"port": 8123},  # nested keys merge deeply
    }
    merged = merged_config(overrides)
    print("Merged config (file + env + overrides):")
    for key, value in merged.items():
        print(f"  {key}: {value!r}")
    print()

    print(f"Effective default_mode: {merged.get('default_mode')}")


if __name__ == "__main__":
    main()
