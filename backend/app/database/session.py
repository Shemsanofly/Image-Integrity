"""SQLite engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def create_sqlite_engine(database_path: Path) -> Engine:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{database_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record) -> None:  # pragma: no cover - trivial
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


# Incremented whenever a table definition changes. Stored in SQLite's PRAGMA user_version.
#   1 = Milestone 1 schema (never written; M1 databases have user_version 0)
#   2 = Milestone 2: attack_experiments.result_details
SCHEMA_VERSION = 2


class SchemaVersionError(RuntimeError):
    pass


def init_database(engine: Engine) -> None:
    """Create the schema in a new database, or refuse to start on a database with an older schema.

    There is no migration tool (decision D13). Starting on an outdated database fails loudly instead of
    misbehaving at runtime; development data can be reset with ``scripts/reset_dev_data.sh``.
    """
    # Import models so they are registered on Base.metadata before create_all.
    import app.models  # noqa: F401

    with engine.connect() as conn:
        existing_tables = set(inspect(conn).get_table_names())
        found = conn.execute(text("PRAGMA user_version")).scalar() or 0
    if existing_tables and found != SCHEMA_VERSION:
        raise SchemaVersionError(
            f"Database schema version {found} does not match the application's version {SCHEMA_VERSION}. "
            "This is a development database from an earlier milestone: back it up if needed, then run "
            "scripts/reset_dev_data.sh (removes the database and stored images, keeps the signing key)."
        )
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
