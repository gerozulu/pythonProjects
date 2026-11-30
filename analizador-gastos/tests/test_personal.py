from datetime import date
from decimal import Decimal
import sqlite3

from fastapi.testclient import TestClient
import pytest

from app.analysis import parse_csv
from app.database import initialize, connection
from app.main import app
from app.personal import budget_reference


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GASTOS_DB", str(tmp_path / "personal.db"))
    monkeypatch.setattr("app.main.today_in_colombia", lambda: date(2026, 11, 30))
    with TestClient(app) as client:
        yield client


def profile():
    return {
        "ingreso_monto": "1500000", "ingreso_frecuencia": "quincenal",
        "gastos_principales": [
            {"categoria": "Vivienda", "monto": "800000"},
            {"categoria": "Otro", "monto": "100000", "detalle": "Cuota del equipo de trabajo"},
        ],
    }


def record(client, **changes):
    payload = {"fecha": "2026-11-30", "tipo": "gasto", "categoria": "Alimentacion",
               "monto": "25000", "descripcion": "Almuerzo"}
    return client.post("/api/movements", json={**payload, **changes})


def test_budget_persists_without_creating_transactions(client):
    assert client.get("/api/profile").json()["configurado"] is False
    assert client.put("/api/profile", json=profile()).status_code == 200
    saved = client.get("/api/profile").json()
    assert saved["ingreso_monto"] == "1500000.00"
    assert saved["gastos_principales"][1]["detalle"] == "Cuota del equipo de trabajo"
    result = client.get("/api/summary?dias=15").json()
    assert result["reales"]["total_movimientos"] == 0
    assert result["referencia"]["ingresos_periodo"] == "1500000.00"
    assert result["referencia"]["gastos_principales_periodo"] == "450000.00"
    assert result["referencia"]["balance_planificado"] == "1050000.00"
    result = client.get("/api/summary?dias=30").json()
    assert result["referencia"]["ingresos_periodo"] == "3000000.00"
    changed = {**profile(), "ingreso_monto": "0", "gastos_principales": []}
    assert client.put("/api/profile", json=changed).status_code == 200
    assert client.get("/api/profile").json()["gastos_principales"] == []
    assert client.get("/api/dashboard").json()["total_movimientos"] == 0


@pytest.mark.parametrize("changes", [
    {"categoria": "Otro"}, {"categoria": " otro ", "detalle": "   "},
    {"monto": "-1"}, {"monto": "0"}, {"monto": "NaN"},
    {"monto": "Infinity"}, {"monto": "1.001"}, {"monto": "1000000000000"},
    {"descripcion": "   "}, {"fecha": "2026-02-30"}, {"tipo": "compra"},
    {"detalle": "a" * 501},
])
def test_invalid_manual_input(client, changes):
    assert record(client, **changes).status_code == 422
    assert client.get("/api/dashboard").json()["total_movimientos"] == 0


def test_other_detail_persists_and_is_exported(client):
    result = record(client, categoria="Otro", detalle="  Reparación urgente de la bicicleta  ")
    assert result.status_code == 201
    row = result.json()
    assert row["origen"] == "manual" and row["import_id"] is None
    assert row["detalle"] == "Reparación urgente de la bicicleta"
    exported = client.get("/api/export").content
    assert parse_csv(exported)[0]["detalle"] == row["detalle"]
    assert client.get("/api/imports").json() == []
    assert client.delete(f'/api/movements/{row["id"]}').status_code == 200
    assert client.get("/api/dashboard").json()["total_movimientos"] == 0
    assert client.delete(f'/api/movements/{row["id"]}').status_code == 404


def test_last_15_and_30_days_have_inclusive_boundaries(client):
    for day in ["2026-10-31", "2026-11-01", "2026-11-15", "2026-11-16", "2026-11-30"]:
        assert record(client, fecha=day, monto="10").status_code == 201
    assert record(client, tipo="ingreso", categoria="Trabajo", monto="100").status_code == 201
    assert record(client, fecha="2026-12-01").status_code == 400
    short = client.get("/api/summary?dias=15").json()
    assert short["desde"] == "2026-11-16"
    assert short["hasta"] == "2026-11-30"
    assert short["reales"]["gastos"] == "20.00"
    assert short["porcentaje_ingresos_gastado"] == "20.00"
    long = client.get("/api/summary?dias=30").json()
    assert long["desde"] == "2026-11-01"
    assert long["reales"]["gastos"] == "40.00"
    assert long["reales"]["total_movimientos"] == 5
    assert long["referencia"] is None
    assert client.get("/api/summary?dias=20").status_code == 400


def test_zero_income_summary_and_negative_balance(client):
    assert record(client).status_code == 201
    result = client.get("/api/summary").json()
    assert result["porcentaje_ingresos_gastado"] is None
    assert result["reales"]["balance"] == "-25000.00"


def test_profile_other_requires_detail_and_failed_update_keeps_previous(client):
    client.put("/api/profile", json=profile())
    invalid = profile()
    invalid["gastos_principales"][1]["detalle"] = " "
    assert client.put("/api/profile", json=invalid).status_code == 422
    saved = client.get("/api/profile").json()
    assert len(saved["gastos_principales"]) == 2
    assert saved["gastos_principales"][1]["detalle"] == "Cuota del equipo de trabajo"


@pytest.mark.parametrize("changes", [
    {"ingreso_monto": "-1"}, {"ingreso_monto": "NaN"},
    {"ingreso_frecuencia": "anual"}, {"gastos_principales": [{"categoria": "Vivienda", "monto": "0"}]},
    {"gastos_principales": [{"categoria": "Vivienda", "monto": "1"}] * 31},
])
def test_invalid_budget(client, changes):
    assert client.put("/api/profile", json={**profile(), **changes}).status_code == 422
    assert client.get("/api/profile").json()["configurado"] is False


def test_mixed_sources_and_cascade_deletion(client):
    csv = b"fecha,descripcion,categoria,tipo,monto\n2026-11-20,Compra,Ocio,gasto,10\n"
    imported = client.post("/api/imports", files={"file": ("sample.csv", csv)}).json()
    manual = record(client, monto="20").json()
    data = client.get("/api/dashboard").json()
    imported_row = next(row for row in data["movimientos"] if row["origen"] == "csv")
    assert client.delete(f'/api/movements/{imported_row["id"]}').status_code == 409
    assert client.get("/api/summary?dias=15").json()["reales"]["gastos"] == "30.00"
    assert client.delete(f'/api/imports/{imported["id"]}').status_code == 200
    remaining = client.get("/api/dashboard").json()["movimientos"]
    assert len(remaining) == 1 and remaining[0]["id"] == manual["id"]


def test_month_and_year_boundary(client, monkeypatch):
    monkeypatch.setattr("app.main.today_in_colombia", lambda: date(2027, 1, 5))
    assert client.get("/api/summary?dias=15").json()["desde"] == "2026-12-22"
    assert client.get("/api/summary?dias=30").json()["desde"] == "2026-12-07"


@pytest.mark.parametrize("frequency,expected", [("mensual", "50.00"), ("quincenal", "100.00"), ("semanal", "214.29")])
def test_reference_frequency(frequency, expected):
    result = budget_reference({"ingreso_monto": "100", "ingreso_frecuencia": frequency, "gastos_principales": []}, 15)
    assert result["ingresos_periodo"] == expected


def test_reference_rounding_reconciles():
    result = budget_reference({"ingreso_monto": "1.01", "ingreso_frecuencia": "semanal", "gastos_principales": [{"monto": "0.01"}]}, 15)
    assert Decimal(result["balance_planificado"]) == Decimal(result["ingresos_periodo"]) - Decimal(result["gastos_principales_periodo"])


def test_upgrade_preserves_legacy_database(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    monkeypatch.setenv("GASTOS_DB", str(path))
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE imports (id INTEGER PRIMARY KEY, filename TEXT NOT NULL,
                checksum TEXT NOT NULL UNIQUE, created_at TEXT DEFAULT CURRENT_TIMESTAMP, row_count INTEGER NOT NULL);
            CREATE TABLE movements (id INTEGER PRIMARY KEY,
                import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE,
                fecha TEXT NOT NULL, descripcion TEXT NOT NULL, categoria TEXT NOT NULL,
                tipo TEXT NOT NULL, monto TEXT NOT NULL);
            CREATE INDEX movements_date ON movements(fecha);
            INSERT INTO imports(id,filename,checksum,row_count) VALUES (7,'legacy.csv','abc',1);
            INSERT INTO movements VALUES (42,7,'2026-11-20','Original','Servicios','gasto','500.00');
        """)
    initialize()
    initialize()  # Restarting the app must be idempotent.
    with connection() as db:
        original = dict(db.execute("SELECT * FROM movements WHERE id=42").fetchone())
        assert original["monto"] == "500.00" and original["origen"] == "csv"
        assert original["import_id"] == 7 and original["detalle"] == ""
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        db.execute("INSERT INTO movements(fecha,descripcion,categoria,tipo,monto,origen) VALUES ('2026-11-30','Manual','Otro','gasto','1.00','manual')")
        db.execute("DELETE FROM imports WHERE id=7")
        remaining = db.execute("SELECT * FROM movements").fetchall()
        assert len(remaining) == 1 and remaining[0]["origen"] == "manual"
