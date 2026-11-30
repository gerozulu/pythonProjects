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
        # Explicit transaction also makes the legacy table migration atomic.
        db.execute("BEGIN")
        db.execute("""CREATE TABLE IF NOT EXISTS imports (
            id INTEGER PRIMARY KEY, filename TEXT NOT NULL,
            checksum TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            row_count INTEGER NOT NULL
        )""")
        columns = {row["name"]: row for row in db.execute("PRAGMA table_info(movements)")}
        legacy = bool(columns and columns["import_id"]["notnull"])
        if legacy:
            db.execute("ALTER TABLE movements RENAME TO movements_v1")
        db.execute("""CREATE TABLE IF NOT EXISTS movements (
            id INTEGER PRIMARY KEY,
            import_id INTEGER REFERENCES imports(id) ON DELETE CASCADE,
            fecha TEXT NOT NULL, descripcion TEXT NOT NULL,
            categoria TEXT NOT NULL, tipo TEXT NOT NULL CHECK(tipo IN ('ingreso','gasto')),
            monto TEXT NOT NULL,
            detalle TEXT NOT NULL DEFAULT '',
            origen TEXT NOT NULL DEFAULT 'csv' CHECK(origen IN ('csv','manual')),
            CHECK ((origen = 'manual' AND import_id IS NULL) OR
                   (origen = 'csv' AND import_id IS NOT NULL))
        )""")
        if legacy:
            db.execute("""INSERT INTO movements
                (id,import_id,fecha,descripcion,categoria,tipo,monto)
                SELECT id,import_id,fecha,descripcion,categoria,tipo,monto FROM movements_v1""")
            db.execute("DROP TABLE movements_v1")
        db.execute("CREATE INDEX IF NOT EXISTS movements_date ON movements(fecha)")
        db.execute("""CREATE TABLE IF NOT EXISTS profile (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            ingreso_monto TEXT NOT NULL,
            ingreso_frecuencia TEXT NOT NULL CHECK(ingreso_frecuencia IN ('mensual','quincenal','semanal')),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS budget_expenses (
            id INTEGER PRIMARY KEY,
            profile_id INTEGER NOT NULL REFERENCES profile(id) ON DELETE CASCADE,
            categoria TEXT NOT NULL, monto TEXT NOT NULL,
            detalle TEXT NOT NULL DEFAULT ''
        )""")
