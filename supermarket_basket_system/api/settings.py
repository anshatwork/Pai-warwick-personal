"""Which browser origins may call the API, read from an environment variable so
a deployed frontend can be allowed without editing code.

    BASKET_CORS_ORIGINS  comma-separated list of frontend origins

The database and config file overrides (BASKET_DATABASE, BASKET_CONFIG) live in
basket_system/config.py because the CLI uses them too.
"""

from __future__ import annotations

import os

# Origins of local frontend dev servers (Vite, Create React App).
DEFAULT_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]


def cors_origins() -> list[str]:
    raw = os.environ.get("BASKET_CORS_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return origins or list(DEFAULT_ORIGINS)
