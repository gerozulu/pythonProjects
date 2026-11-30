from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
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
from .personal import MovementInput, ProfileInput, budget_reference, money, today_in_colombia

BASE = Path(__file__).resolve().parent


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="Cuenta Clara · Financial Analytics", version="1.1.0", lifespan=lifespan)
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
            db.executemany("INSERT INTO movements(import_id,fecha,descripcion,categoria,tipo,monto,detalle) VALUES (?,?,?,?,?,?,?)", [(import_id, r["fecha"], r["descripcion"], r["categoria"], r["tipo"], r["monto"], r.get("detalle", "")) for r in rows])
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
    fields = ["fecha", "descripcion", "categoria", "tipo", "monto", "detalle"]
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


def load_profile():
    with connection() as db:
        profile = db.execute("SELECT * FROM profile WHERE id=1").fetchone()
        if not profile:
            return {"configurado": False, "gastos_principales": []}
        expenses = db.execute("SELECT categoria,monto,detalle FROM budget_expenses WHERE profile_id=1 ORDER BY id")
        return {"configurado": True, "ingreso_monto": profile["ingreso_monto"],
                "ingreso_frecuencia": profile["ingreso_frecuencia"],
                "updated_at": profile["updated_at"],
                "gastos_principales": [dict(row) for row in expenses]}


@app.get("/api/profile")
def get_profile():
    return load_profile()


@app.put("/api/profile")
def save_profile(profile: ProfileInput):
    """Save a reference budget without creating any real transactions."""
    with connection() as db:
        db.execute("""INSERT INTO profile(id,ingreso_monto,ingreso_frecuencia) VALUES (1,?,?)
            ON CONFLICT(id) DO UPDATE SET ingreso_monto=excluded.ingreso_monto,
            ingreso_frecuencia=excluded.ingreso_frecuencia, updated_at=CURRENT_TIMESTAMP""",
            (money(profile.ingreso_monto), profile.ingreso_frecuencia))
        db.execute("DELETE FROM budget_expenses WHERE profile_id=1")
        db.executemany("INSERT INTO budget_expenses(profile_id,categoria,monto,detalle) VALUES (1,?,?,?)",
                       [(item.categoria, money(item.monto), item.detalle) for item in profile.gastos_principales])
    return load_profile()


@app.post("/api/movements", status_code=201)
def create_movement(movement: MovementInput):
    if movement.fecha > today_in_colombia():
        raise HTTPException(400, "La fecha de un movimiento real no puede estar en el futuro")
    with connection() as db:
        cursor = db.execute("""INSERT INTO movements
            (fecha,descripcion,categoria,tipo,monto,detalle,origen)
            VALUES (?,?,?,?,?,?,'manual')""",
            (movement.fecha.isoformat(), movement.descripcion, movement.categoria,
             movement.tipo, money(movement.monto), movement.detalle))
        return dict(db.execute("SELECT * FROM movements WHERE id=?", (cursor.lastrowid,)).fetchone())


@app.delete("/api/movements/{movement_id}")
def delete_movement(movement_id: int):
    with connection() as db:
        row = db.execute("SELECT origen FROM movements WHERE id=?", (movement_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Movimiento no encontrado")
        if row["origen"] != "manual":
            raise HTTPException(409, "Este movimiento pertenece a un CSV; elimínalo desde su importación")
        db.execute("DELETE FROM movements WHERE id=?", (movement_id,))
    return {"deleted": movement_id}


@app.get("/api/summary")
def personal_summary(dias: int = Query(30)):
    if dias not in {15, 30}:
        raise HTTPException(400, "Selecciona un período de 15 o 30 días")
    end = today_in_colombia()
    start = end - timedelta(days=dias - 1)
    actual = summarize(filtered_rows(start, end))
    profile = load_profile()
    income = Decimal(actual["ingresos"])
    expense = Decimal(actual["gastos"])
    return {
        "dias": dias, "desde": start.isoformat(), "hasta": end.isoformat(),
        "zona_horaria": "America/Bogota", "reales": actual,
        "porcentaje_ingresos_gastado": money(expense / income * 100) if income else None,
        "referencia": budget_reference(profile, dias) if profile["configurado"] else None,
    }
