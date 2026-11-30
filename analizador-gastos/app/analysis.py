"""CSV parsing and financial calculations, independent of HTTP and storage."""
import csv
import io
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10000
REQUIRED = {"fecha", "descripcion", "categoria", "tipo", "monto"}


class DataError(ValueError):
    pass


def parse_csv(content: bytes) -> list[dict]:
    if len(content) > MAX_BYTES:
        raise DataError("El archivo supera el límite de 2 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DataError("Guarda el CSV con codificación UTF-8") from exc
    if not text.strip():
        raise DataError("El archivo está vacío")
    first_line = text.splitlines()[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter, strict=True)
    try:
        headers = [h.strip().lower() for h in (reader.fieldnames or [])]
        if len(headers) != len(set(headers)):
            raise DataError("Hay columnas duplicadas")
        if not REQUIRED.issubset(headers):
            raise DataError("Faltan columnas: " + ", ".join(sorted(REQUIRED - set(headers))))
        reader.fieldnames = headers
        movements = []
        for number, row in enumerate(reader, start=2):
            if len(movements) >= MAX_ROWS:
                raise DataError("El archivo supera los 10000 movimientos")
            if None in row or any(row.get(key) is None for key in REQUIRED):
                raise DataError(f"Fila {number}: cantidad de campos incorrecta")
            values = {key: row[key].strip() for key in REQUIRED}
            if any(not value for value in values.values()):
                raise DataError(f"Fila {number}: todos los campos son obligatorios")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", values["fecha"]):
                raise DataError(f"Fila {number}: usa fecha AAAA-MM-DD")
            try:
                date.fromisoformat(values["fecha"])
            except ValueError as exc:
                raise DataError(f"Fila {number}: fecha inexistente") from exc
            values["tipo"] = values["tipo"].lower()
            if values["tipo"] not in {"ingreso", "gasto"}:
                raise DataError(f"Fila {number}: tipo debe ser ingreso o gasto")
            raw_amount = values["monto"]
            if not re.fullmatch(r"\d+(?:\.\d{1,2})?", raw_amount):
                raise DataError(f"Fila {number}: monto positivo, sin separador de miles y con hasta 2 decimales")
            try:
                amount = Decimal(raw_amount)
            except InvalidOperation as exc:
                raise DataError(f"Fila {number}: monto inválido") from exc
            if not Decimal("0") < amount <= Decimal("999999999999.99"):
                raise DataError(f"Fila {number}: monto fuera de rango")
            if len(values["descripcion"]) > 300 or len(values["categoria"]) > 80:
                raise DataError(f"Fila {number}: descripción o categoría demasiado larga")
            detail = (row.get("detalle") or "").strip()
            if len(detail) > 500:
                raise DataError(f"Fila {number}: información extra demasiado larga")
            # Do not add an empty key: preserve checksums of existing imports.
            if detail:
                values["detalle"] = detail
            values["monto"] = format(amount, ".2f")
            movements.append(values)
    except csv.Error as exc:
        raise DataError("El CSV tiene comillas o estructura inválidas") from exc
    if not movements:
        raise DataError("El archivo no contiene movimientos")
    return movements


def summarize(movements: list[dict]) -> dict:
    income = expense = Decimal("0")
    categories = defaultdict(Decimal)
    months = {}
    for row in movements:
        amount = Decimal(row["monto"])
        month = row["fecha"][:7]
        monthly = months.setdefault(month, {"ingresos": Decimal("0"), "gastos": Decimal("0")})
        if row["tipo"] == "ingreso":
            income += amount
            monthly["ingresos"] += amount
        else:
            expense += amount
            categories[row["categoria"]] += amount
            monthly["gastos"] += amount
    return {
        "total_movimientos": len(movements),
        "ingresos": format(income, ".2f"),
        "gastos": format(expense, ".2f"),
        "balance": format(income - expense, ".2f"),
        "gastos_por_categoria": {key: format(value, ".2f") for key, value in sorted(categories.items(), key=lambda pair: pair[1], reverse=True)},
        "por_mes": [{"mes": month, **{key: format(value, ".2f") for key, value in values.items()}} for month, values in sorted(months.items())],
    }
