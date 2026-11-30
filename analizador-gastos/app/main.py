from fastapi import FastAPI
from decimal import Decimal, InvalidOperation
app = FastAPI(title="Analizador de gastos")


@app.get("/health")
def health():
    return {"status": "ok"}

import csv
import io

from fastapi import HTTPException, UploadFile



@app.post("/analyze")
async def analyze(file: UploadFile):
    content = await file.read()

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "El archivo debe estar en UTF-8")

    reader = csv.DictReader(io.StringIO(text))
    print("Columnas detectadas:", reader.fieldnames)
    required = {"fecha", "descripcion", "categoria", "tipo", "monto"}

    if not required.issubset(set(reader.fieldnames or [])):
        raise HTTPException(400, "Faltan columnas obligatorias")

    ingresos = Decimal("0")
    gastos = Decimal("0")
    por_categoria = {}
    cantidad = 0

    for fila, movimiento in enumerate(reader, start=2):
        tipo = (movimiento.get("tipo") or "").strip().lower()
        categoria = (movimiento.get("categoria") or "").strip()

        if tipo not in {"ingreso", "gasto"}:
            raise HTTPException(400, f"Fila {fila}: tipo inválido")

        if not categoria:
            raise HTTPException(400, f"Fila {fila}: falta categoría")

        try:
            monto = Decimal(movimiento.get("monto") or "")
        except InvalidOperation:
            raise HTTPException(400, f"Fila {fila}: monto inválido")

        if not monto.is_finite() or monto <= 0:
            raise HTTPException(
                400, f"Fila {fila}: el monto debe ser positivo y finito"
            )

        if tipo == "ingreso":
            ingresos += monto
        else:
            gastos += monto
            por_categoria[categoria] = (
                por_categoria.get(categoria, Decimal("0")) + monto
            )

        cantidad += 1

    if cantidad == 0:
        raise HTTPException(400, "El archivo no contiene movimientos")

    return {
        "total_movimientos": cantidad,
        "ingresos": str(ingresos),
        "gastos": str(gastos),
        "balance": str(ingresos - gastos),
        "gastos_por_categoria": {
            categoria: str(total)
            for categoria, total in por_categoria.items()
        },
    }    