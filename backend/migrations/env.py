from alembic import context

from app.db.models import Base
from app.db.session import get_engine


def include_name(name, type_, parent_names):
    # Procrastinate owns its tables and changes them with its own migrations.
    return not (type_ == "table" and name.startswith("procrastinate_"))


with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()
