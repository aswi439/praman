"""Alembic environment.

The URL comes from ``sqlalchemy.url`` (set by the app or the CLI) or from
``DYNAMISM_DATABASE_URL``. Paths are explicit so the CLI works from the repository root
on Windows.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

HERE = Path(__file__).resolve()
REPO_ROOT = HERE.parents[2]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from dynamism.db.base import Base  # noqa: E402
from dynamism.db import auth_models  # noqa: E402,F401  (Phase 12 RBAC tables)
from dynamism.db import models  # noqa: E402,F401  (import registers the tables)
from dynamism.db import security_models  # noqa: E402,F401  (Phase 10 tables)

config = context.config

if config.config_file_name is not None:
    try:
        fileConfig(config.config_file_name)
    except Exception:  # logging config is optional for programmatic use
        pass

if not config.get_main_option("sqlalchemy.url"):
    default = os.environ.get("DYNAMISM_DATABASE_URL")
    if default:
        config.set_main_option("sqlalchemy.url", default)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
