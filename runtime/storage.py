"""Open the small SQLite store and apply local migrations atomically."""
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

from runtime.errors import BusinessError

BASE = Path(__file__).resolve().parents[1]
DOMAIN = BASE / "domain"


def location():
    return Path(os.environ.get("SERVICE_DATABASE", "./data/service.sqlite3"))


def keeper(path=None):
    """Open the long-lived WAL connection a serving process holds for its lifetime.

    While it is open SQLite neither deletes nor recreates the -wal file between
    requests, and request connections can skip auto-checkpointing because the worker
    folds the log on its own schedule.  Closing it on shutdown truncates the WAL.
    """
    conn = connect(path, checkpoint=False)
    return conn


def statements(path):
    buffer = []
    for line in path.read_text(encoding="utf-8").splitlines(keepends=True):
        buffer.append(line)
        value = "".join(buffer)
        if sqlite3.complete_statement(value):
            yield value.strip()
            buffer.clear()
    if any(line.strip() and not line.lstrip().startswith("--") for line in buffer):
        raise RuntimeError(f"Incomplete SQL in {path.name}")


def initialize(conn):
    schema = DOMAIN / "schema.sql"
    migrations = sorted((DOMAIN / "migrations").glob("*.sql"))
    expected = [key for key, _ in _schema_files(schema, migrations)]
    known = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_metadata'"
    ).fetchone()
    if known and set(expected) <= {row["name"] for row in conn.execute(
        "SELECT name FROM service_metadata WHERE name IN (%s)" % ",".join("?" * len(expected)),
        expected,
    )}:
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        for sql in statements(BASE / "runtime" / "schema.sql"):
            conn.execute(sql)
        for key, path in _schema_files(schema, migrations):
            if not path.is_file() or conn.execute(
                "SELECT 1 FROM service_metadata WHERE name=?", (key,),
            ).fetchone():
                continue
            for sql in statements(path):
                conn.execute(sql)
            conn.execute("INSERT INTO service_metadata VALUES (?, 'applied')", (key,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def _schema_files(schema, migrations):
    return [("schema:domain", schema), *((f"schema:{p.name}", p) for p in migrations)]


def connect(path=None, *, checkpoint=True):
    path = Path(path) if path is not None else location()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=8)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        # WAL keeps the file consistent through a crash; NORMAL drops the per-commit fsync
        # that was stretching two simultaneous shift opens past the latency budget.
        conn.execute("PRAGMA synchronous=NORMAL")
        if not checkpoint:
            # Let a background connection fold the WAL back during its own idle slot.
            # A request-time auto-checkpoint otherwise stalls a concurrent reader for
            # hundreds of milliseconds exactly while two shifts are opening together.
            conn.execute("PRAGMA wal_autocheckpoint=0")
        initialize(conn)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(path=None, *, write=True, checkpoint=True):
    conn = connect(path, checkpoint=checkpoint)
    try:
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except sqlite3.IntegrityError as error:
        conn.rollback()
        raise BusinessError("This record conflicts with persistent constraints", code="constraint") from error
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
