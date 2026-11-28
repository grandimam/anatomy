"""Parser adapters (see bench/SCHEMA.md).

Importing this package loads KEY=VALUE pairs from bench/.env (gitignored) into
the environment, without overriding variables that are already set, so
LLM-based baselines can find their API keys.
"""

import os
from pathlib import Path


def _load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


_load_env_file(Path(__file__).resolve().parent.parent / ".env")
