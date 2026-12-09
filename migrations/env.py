"""Alembic environment configured from application settings."""

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import settings
from app.db.base import Base, import_models

import_models()

target_metadata = Base.metadata
is_sqlite = settings.DATABASE_URL.startswith("sqlite")


def _configure(connection=None) -> None:
    context.configure(
        connection=connection,
        url=None if connection is not None else settings.DATABASE_URL,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=is_sqlite,
    )


def run_migrations_offline() -> None:
    _configure()
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(settings.DATABASE_URL, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        _configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
