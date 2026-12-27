"""Database engine and session management.

SQLite is configured once, in one place: WAL, foreign keys on, a busy timeout, and an
8 KiB page size. Tests build the schema with ``create_all``; real deployments use
Alembic migrations (``database/migrations``).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker  # noqa: F401 - Session used in annotations

from ..db.base import Base, utcnow
from ..db.models import AppProfile

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _apply_sqlite_pragmas(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def make_engine(database_url: str) -> Engine:
    is_sqlite = database_url.startswith("sqlite")
    is_file_sqlite = is_sqlite and ":memory:" not in database_url
    if is_file_sqlite:
        path = database_url.replace("sqlite:///", "", 1)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    pool_kwargs: dict[str, object] = {}
    if is_file_sqlite:
        pool_kwargs = {
            "pool_size": 25,
            "max_overflow": 50,
            "pool_timeout": 5,
            "pool_pre_ping": True,
            "pool_recycle": 1800,
        }
    engine = create_engine(
        database_url,
        future=True,
        connect_args={"check_same_thread": False} if is_sqlite else {},
        **pool_kwargs,
    )
    if is_sqlite:
        event.listen(engine, "connect", _apply_sqlite_pragmas)
        event.listen(engine, "connect", _set_page_size)
        event.listen(engine, "before_cursor_execute", _before_sqlite_write)
        event.listen(engine, "commit", _after_sqlite_transaction)
        event.listen(engine, "rollback", _after_sqlite_transaction)
        event.listen(engine, "checkin", _on_pool_checkin_or_invalidate)
        event.listen(engine, "invalidate", _on_pool_checkin_or_invalidate)
    return engine


# SQLite allows one writer. Threads in this process take one process-wide lock at the
# first write of a transaction and hold it until commit or rollback. Waiting here,
# before touching the database, avoids SQLite lock-upgrade errors and avoids holding
# the SQLite write lock while waiting for another Python lock (for example the audit
# hash-chain lock). Read-only transactions do not take this lock.
#
# Use an owner-tracked Condition instead of threading.RLock so that if a pooled
# connection is rolled back, closed, or garbage-collected on a different thread,
# _release_write still releases the lock cleanly instead of leaking it permanently.
_WRITE_COND = threading.Condition()
_WRITE_OWNER: int | None = None
_WRITE_DEPTH = 0
_HELD_CONNECTIONS: dict[int, int] = {}
_WRITE_VERBS = ("INSERT", "UPDATE", "DELETE", "REPLACE", "CREATE", "DROP", "ALTER", "VACUUM", "REINDEX")


def _connection_key(conn) -> int:  # type: ignore[no-untyped-def]
    try:
        return id(conn.connection.dbapi_connection)
    except AttributeError:
        return id(conn)


def _acquire_write(conn) -> None:  # type: ignore[no-untyped-def]
    global _WRITE_OWNER, _WRITE_DEPTH
    key = _connection_key(conn)
    tid = threading.get_ident()
    with _WRITE_COND:
        if key in _HELD_CONNECTIONS:
            return
        while _WRITE_OWNER is not None and tid != _WRITE_OWNER:
            _WRITE_COND.wait()
        _WRITE_OWNER = tid
        _WRITE_DEPTH += 1
        _HELD_CONNECTIONS[key] = tid


def _release_write(conn) -> None:  # type: ignore[no-untyped-def]
    global _WRITE_OWNER, _WRITE_DEPTH
    key = _connection_key(conn)
    with _WRITE_COND:
        if _HELD_CONNECTIONS.pop(key, None) is None:
            return
        if _WRITE_DEPTH > 0:
            _WRITE_DEPTH -= 1
        if _WRITE_DEPTH == 0:
            _WRITE_OWNER = None
            _WRITE_COND.notify_all()


def _before_sqlite_write(conn, cursor, statement, parameters, context, executemany) -> None:  # type: ignore[no-untyped-def]
    words = statement.lstrip().split(None, 1)
    verb = words[0].upper() if words else ""
    if verb in _WRITE_VERBS or (verb == "WITH" and (" INSERT " in statement.upper() or " UPDATE " in statement.upper() or " DELETE " in statement.upper())):
        _acquire_write(conn)


def _after_sqlite_transaction(conn) -> None:  # type: ignore[no-untyped-def]
    _release_write(conn)


def _on_pool_checkin_or_invalidate(dbapi_connection, _connection_record, _exception=None) -> None:  # type: ignore[no-untyped-def]
    global _WRITE_OWNER, _WRITE_DEPTH
    if dbapi_connection is None:
        return
    key = id(dbapi_connection)
    with _WRITE_COND:
        if _HELD_CONNECTIONS.pop(key, None) is None:
            return
        if _WRITE_DEPTH > 0:
            _WRITE_DEPTH -= 1
        if _WRITE_DEPTH == 0:
            _WRITE_OWNER = None
            _WRITE_COND.notify_all()


def acquire_write_lock(session: Session) -> None:
    """Take the process-wide SQLite write lock for this session's connection.

    Call this before taking a Python lock that is also acquired while holding the
    SQLite write lock, so lock order is always SQLite write lock then Python lock.
    """
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "sqlite":
        _acquire_write(session.connection())


def _set_page_size(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
    # Only effective on a new database; harmless afterwards.
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA page_size=8192")
    finally:
        cursor.close()


def init_engine(database_url: str) -> Engine:
    global _engine, _session_factory
    _engine = make_engine(database_url)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    return _engine


def get_engine() -> Engine:
    if _engine is None:
        raise RuntimeError("database engine is not initialised")
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        raise RuntimeError("database engine is not initialised")
    return _session_factory


def session_scope() -> Session:
    return get_session_factory()()


@contextmanager
def transaction() -> Iterator[Session]:
    session = session_scope()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def create_schema(database_url: str) -> Engine:
    """Create every table. Used by tests and by ``dynamism init-db --create``."""
    engine = init_engine(database_url)
    Base.metadata.create_all(engine)
    seed_local_profile()
    return engine


def seed_local_profile(database_url: str | None = None) -> None:
    from ..services.auth.service import ensure_default_admin

    def _seed(session: Session) -> None:
        if session.get(AppProfile, "prf_local") is None:
            session.add(AppProfile(id="prf_local", display_name="Local user", created_at=utcnow()))
        ensure_default_admin(session)

    if _session_factory is not None:
        with transaction() as session:
            _seed(session)
        return
    if database_url:
        engine = make_engine(database_url)
        factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
        try:
            with factory() as session:
                _seed(session)
                session.commit()
        finally:
            engine.dispose()


def database_health(session: Session | None = None) -> dict[str, object]:
    try:
        if session is not None:
            session.execute(text("SELECT 1"))
            profile = session.get(AppProfile, "prf_local")
        else:
            with transaction() as owned:
                owned.execute(text("SELECT 1"))
                profile = owned.get(AppProfile, "prf_local")
        return {"status": "ok", "profile": profile.display_name if profile else None}
    except Exception as exc:  # pragma: no cover - defensive
        return {"status": "unavailable", "reason": type(exc).__name__}
