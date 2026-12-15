from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from src.config import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "Alembic schema upgrades require a configured PostgreSQL database"
    )

engine = create_engine(make_url(DATABASE_URL).set(drivername="postgresql+pg8000"))
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
