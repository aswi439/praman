"""Database bootstrap: apply migrations and seed the local profile."""

from __future__ import annotations

from ..config import Settings
from .migrate import upgrade_database
from .session import seed_local_profile


def ensure_database(settings: Settings) -> None:
    """Bring the database to head. Idempotent, safe to run at every start."""
    url = settings.effective_database_url
    upgrade_database(url)
    seed_local_profile(database_url=url)
