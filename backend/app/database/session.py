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
#   0 = Milestone 1 databases (never stamped) - not migratable, must be reset
#   2 = Milestone 2: attack_experiments.result_details
#   3 = Milestone 3: images.perceptual_hash
SCHEMA_VERSION = 3

# Additive, data-preserving migrations: from_version -> SQL statements reaching from_version + 1.
MIGRATIONS: dict[int, list[str]] = {
    2: ["ALTER TABLE images ADD COLUMN perceptual_hash VARCHAR(16)"],
}


class SchemaVersionError(RuntimeError):
    pass


def init_database(engine: Engine) -> int | None:
    """Create the schema, migrate an older supported schema, or refuse to start.

    Returns the version that was migrated from (``None`` if no migration ran). There is no general
    migration tool (decision D13); only the additive steps in ``MIGRATIONS`` are applied. Unsupported old
    databases fail loudly; development data can be reset with ``scripts/reset_dev_data.sh``.
    """
    # Import models so they are registered on Base.metadata before create_all.
    import app.models  # noqa: F401

    with engine.connect() as conn:
        existing_tables = set(inspect(conn).get_table_names())
        found = conn.execute(text("PRAGMA user_version")).scalar() or 0

    migrated_from: int | None = None
    if existing_tables and found != SCHEMA_VERSION:
        if found not in MIGRATIONS or found > SCHEMA_VERSION:
            raise SchemaVersionError(
                f"Database schema version {found} does not match the application's version {SCHEMA_VERSION} "
                "and cannot be migrated automatically. Back up the database if needed, then run "
                "scripts/reset_dev_data.sh (removes the database and stored images, keeps the signing key)."
            )
        migrated_from = found
        with engine.begin() as conn:
            version = found
            while version < SCHEMA_VERSION:
                for statement in MIGRATIONS[version]:
                    conn.execute(text(statement))
                version += 1
            conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))

    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
    return migrated_from


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
