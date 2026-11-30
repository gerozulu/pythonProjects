from contextlib import asynccontextmanager
from datetime import date
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .analysis import DataError, MAX_BYTES, parse_csv, summarize
from .database import connection, initialize

BASE = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="Cuenta Clara · Financial Analytics", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


async def read_movements(file):
    try:
        return parse_csv(await file.read(MAX_BYTES + 1))
    except DataError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        await file.close()


@app.post("/analyze")
async def analyze(file: UploadFile):
    """Analyze a CSV without saving it (compatible with the initial project)."""
    return summarize(await read_movements(file))


@app.post("/api/imports", status_code=201)
async def import_csv(file: UploadFile):
    """Validate every row before saving the complete file in one transaction."""
    rows = await read_movements(file)
    checksum = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    try:
        with connection() as db:
            cursor = db.execute("INSERT INTO imports(filename, checksum, row_count) VALUES (?,?,?)", ((file.filename or "archivo.csv")[:200], checksum, len(rows)))
            import_id = cursor.lastrowid
            db.executemany("INSERT INTO movements(import_id,fecha,descripcion,categoria,tipo,monto) VALUES (?,?,?,?,?,?)", [(import_id, r["fecha"], r["descripcion"], r["categoria"], r["tipo"], r["monto"]) for r in rows])
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "Este archivo ya fue importado") from exc
    return {"id": import_id, **summarize(rows)}


def filtered_rows(desde=None, hasta=None, categoria=None, tipo=None):
    if desde and hasta and desde > hasta:
        raise HTTPException(400, "La fecha inicial debe ser anterior a la final")
    clauses, args = [], []
    for column, operator, value in [("fecha", ">=", desde), ("fecha", "<=", hasta), ("categoria", "=", categoria), ("tipo", "=", tipo)]:
        if value:
            clauses.append(f"{column} {operator} ?")
            args.append(str(value))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with connection() as db:
        return [dict(row) for row in db.execute("SELECT * FROM movements" + where + " ORDER BY fecha DESC, id DESC", args)]


@app.get("/api/dashboard")
def get_dashboard(desde: date | None = None, hasta: date | None = None, categoria: str | None = None, tipo: str | None = Query(None, pattern="^(ingreso|gasto)$"), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    rows = filtered_rows(desde, hasta, categoria, tipo)
    offset = (page - 1) * page_size
    with connection() as db:
        categories = [r[0] for r in db.execute("SELECT DISTINCT categoria FROM movements ORDER BY categoria")]
    return {**summarize(rows), "movimientos": rows[offset:offset + page_size], "categorias": categories, "page": page, "page_size": page_size}


@app.get("/api/export")
def export_csv(desde: date | None = None, hasta: date | None = None, categoria: str | None = None, tipo: str | None = Query(None, pattern="^(ingreso|gasto)$")):
    rows = filtered_rows(desde, hasta, categoria, tipo)
    stream = io.StringIO(newline="")
    fields = ["fecha", "descripcion", "categoria", "tipo", "monto"]
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        # Neutralize spreadsheet formulas in untrusted textual cells.
        safe = {key: ("'" + str(row[key]) if str(row[key]).lstrip().startswith(("=", "+", "-", "@")) else row[key]) for key in fields}
        writer.writerow(safe)
    return Response("\ufeff" + stream.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="movimientos-filtrados.csv"'})


@app.get("/api/imports")
def list_imports():
    with connection() as db:
        return [dict(row) for row in db.execute("SELECT id,filename,created_at,row_count FROM imports ORDER BY id DESC")]


@app.delete("/api/imports/{import_id}")
def delete_import(import_id: int):
    with connection() as db:
        if not db.execute("DELETE FROM imports WHERE id=?", (import_id,)).rowcount:
            raise HTTPException(404, "Importación no encontrada")
    return {"deleted": import_id}


@app.get("/api/sample")
def sample_csv():
    return FileResponse(BASE.parent / "data" / "demo.csv", media_type="text/csv", filename="demo.csv")
