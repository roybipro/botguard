"""Alembic environment. The database address comes from BOTGUARD_DATABASE_URL."""

from alembic import context

from botguard.db import get_engine
from botguard.models import Base

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
