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


# ---- sign-in settings (docs/ROLES_LOGIN_DEALS.md) ---------------------------
#   BASKET_MANAGER_EMAILS   comma-separated emails that become managers on first sign-in
#   BASKET_GOOGLE_CLIENT_ID OAuth client id for Google sign-in; unset turns it off
#   BASKET_SESSION_DAYS     how long a session lasts (default 7)
def manager_emails() -> list[str]:
    return [e.strip().lower() for e in os.environ.get("BASKET_MANAGER_EMAILS", "").split(",") if e.strip()]


def google_client_id() -> str | None:
    return os.environ.get("BASKET_GOOGLE_CLIENT_ID", "").strip() or None


def mock_login_enabled() -> bool:
    """BASKET_MOCK_LOGIN=1 turns on demo sign-in as any role or member. Never on a real server."""
    return os.environ.get("BASKET_MOCK_LOGIN", "").strip().lower() in {"1", "true", "yes"}


def session_days() -> int:
    return int(os.environ.get("BASKET_SESSION_DAYS", "7"))
