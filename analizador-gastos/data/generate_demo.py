import csv
import random
from datetime import date
from pathlib import Path

rng = random.Random(42)
rows = []
for month in range(1, 13):
    rows.append([date(2026, month, 1).isoformat(), "Salario de ejemplo", "Trabajo", "ingreso", "2800000.00"])
    for day in range(2, 29):
        category, description, low, high = rng.choice([
            ("Alimentacion", "Compra de alimentos", 12000, 95000),
            ("Transporte", "Transporte diario", 6000, 25000),
            ("Ocio", "Actividad recreativa", 15000, 85000),
            ("Servicios", "Servicio del hogar", 25000, 110000),
            ("Educacion", "Material de estudio", 15000, 60000),
        ])
        rows.append([date(2026, month, day).isoformat(), description, category, "gasto", str(rng.randrange(low, high, 1000)) + ".00"])
    rows.append([date(2026, month, 15).isoformat(), "Trabajo independiente de ejemplo", "Freelance", "ingreso", "350000.00"])
with (Path(__file__).resolve().parents[1] / "data" / "demo.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["fecha", "descripcion", "categoria", "tipo", "monto"])
    writer.writerows(rows)
print(f"Generated {len(rows)} synthetic movements")
