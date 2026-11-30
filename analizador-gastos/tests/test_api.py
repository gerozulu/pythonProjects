import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.analysis import parse_csv, summarize, DataError, MAX_BYTES

HEADER = 'fecha,descripcion,categoria,tipo,monto\n'
VALID = (HEADER + '2026-11-01,Salario,Trabajo,ingreso,1500000\n2026-11-02,Compra,Alimentacion,gasto,120000\n2026-11-03,Bus,Transporte,gasto,6000\n2026-11-04,Internet,Servicios,gasto,80000\n2026-11-05,Almuerzo,Alimentacion,gasto,18000\n').encode()

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('GASTOS_DB', str(tmp_path / 'test.db'))
    with TestClient(app) as client:
        yield client


def test_original_totals():
    result = summarize(parse_csv(VALID))
    assert result['ingresos'] == '1500000.00'
    assert result['gastos'] == '224000.00'
    assert result['balance'] == '1276000.00'
    assert result['gastos_por_categoria']['Alimentacion'] == '138000.00'


@pytest.mark.parametrize('row', [
    '2026-02-30,Compra,Comida,gasto,10',
    '2026-2-01,Compra,Comida,gasto,10',
    '2026-02-01,Compra,Comida,gasto,-10',
    '2026-02-01,Compra,Comida,gasto,NaN',
    '2026-02-01,Compra,Comida,gasto,Infinity',
    '2026-02-01,Compra,Comida,gasto,0',
    '2026-02-01,Compra,Comida,gasto,1.001',
    '2026-02-01,Compra,Comida,compra,10',
    '2026-02-01,Compra,,gasto,10',
    '2026-02-01,Compra,Comida,gasto,10,extra',
    '2026-02-01,Compra,Comida,gasto',
])
def test_invalid_rows(row):
    with pytest.raises(DataError):
        parse_csv((HEADER + row).encode())


def test_semicolon_bom_and_headers():
    rows = parse_csv(('\ufeff FECHA ;descripcion;categoria;tipo;monto\n2026-01-01;Pago;Trabajo;INGRESO;0.10').encode())
    assert rows[0]['monto'] == '0.10'


def test_decimal_precision():
    rows = parse_csv((HEADER+'2026-01-01,A,X,ingreso,0.10\n2026-01-02,B,X,ingreso,0.20').encode())
    assert summarize(rows)['ingresos'] == '0.30'


@pytest.mark.parametrize('content', [b'', HEADER.encode(), b'otra,columna\n1,2', b'\xff', b'x'*(MAX_BYTES+1)])
def test_invalid_files(content):
    with pytest.raises(DataError):
        parse_csv(content)


def test_import_filter_export_delete(client):
    assert client.get('/').status_code == 200
    assert client.get('/health').json() == {'status':'ok'}
    assert client.post('/analyze',files={'file':('test.csv',VALID)}).json()['balance'] == '1276000.00'
    response=client.post('/api/imports',files={'file':('test.csv',VALID)})
    assert response.status_code == 201
    import_id=response.json()['id']
    assert client.post('/api/imports',files={'file':('test.csv',VALID)}).status_code == 409
    data=client.get('/api/dashboard?tipo=gasto&desde=2026-11-03&page_size=2').json()
    assert data['total_movimientos'] == 3
    assert len(data['movimientos']) == 2
    assert data['gastos'] == '104000.00'
    assert client.get('/api/dashboard?categoria=Alimentacion').json()['gastos'] == '138000.00'
    assert client.get('/api/dashboard?desde=2026-12-01&hasta=2026-01-01').status_code == 400
    assert client.get('/api/dashboard?tipo=invalid').status_code == 422
    export=client.get('/api/export?tipo=ingreso')
    assert 'Salario' in export.text and 'Almuerzo' not in export.text
    assert len(client.get('/api/imports').json()) == 1
    assert client.delete(f'/api/imports/{import_id}').status_code == 200
    assert client.get('/api/dashboard').json()['total_movimientos'] == 0
    assert client.delete(f'/api/imports/{import_id}').status_code == 404


def test_failed_import_is_atomic(client):
    response=client.post('/api/imports',files={'file':('bad.csv',VALID+b'2026-01-01,Bad,X,gasto,hola\n')})
    assert response.status_code == 400
    assert client.get('/api/imports').json() == []
    assert client.get('/api/dashboard').json()['total_movimientos'] == 0


def test_export_neutralizes_formula(client):
    content=(HEADER+'2026-01-01,=SUM(1),X,gasto,10').encode()
    assert client.post('/api/imports',files={'file':('formula.csv',content)}).status_code == 201
    assert "'=SUM(1)" in client.get('/api/export').text
