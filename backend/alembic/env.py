from alembic import context

from database import engine
from models import Base
from models import judge, live, organizer, practice, team, venue  # noqa: F401 - Register tables in Base.metadata.


if context.is_offline_mode():
    # Generate SQL without opening a database connection.
    context.configure(url=engine.url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
