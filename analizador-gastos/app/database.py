"""SQLite persistence. Each request uses a separate connection."""
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager


@contextmanager
def connection():
    path = Path(os.environ.get("GASTOS_DB", str(Path(__file__).resolve().parent.parent / "storage" / "gastos.db")))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY, filename TEXT NOT NULL,
            checksum TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            row_count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS movements (
            id INTEGER PRIMARY KEY,
            import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
            fecha TEXT NOT NULL, descripcion TEXT NOT NULL,
            categoria TEXT NOT NULL, tipo TEXT NOT NULL CHECK(tipo IN ('ingreso','gasto')),
            monto TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS movements_date ON movements(fecha);
        """)
