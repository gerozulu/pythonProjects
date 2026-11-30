# Cuenta Clara · Analizador financiero

Aplicación local para definir un presupuesto, registrar movimientos diarios o importar CSV y explorar ingresos, gastos y balance. Evoluciona la primera API de este repositorio hacia una aplicación de portafolio con persistencia, visualización y pruebas.

## Inicio rápido (Windows / PowerShell)

Desde la raíz del repositorio:

```powershell
cd analizador-gastos
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Abre **http://127.0.0.1:8000** para la interfaz o **http://127.0.0.1:8000/docs** para Swagger. No necesitas Node.js ni ejecutar `npm run dev`. Para detener: Ctrl+C.

Usa Python 3.12 o posterior. Probado con Python 3.14 de 32 bits en Windows; se recomienda 64 bits para incorporar Pandas en una futura versión. Esta entrega usa `csv`, `Decimal` y SQLite de la biblioteca estándar, sin Pandas.

1. Completa **Mi presupuesto habitual**: ingreso por cobro, frecuencia y gastos principales mensuales. Puedes indicar ingreso cero y quitar las filas de gastos que no necesites.
2. Registra un ingreso o gasto real desde **Registrar un movimiento**, sin necesitar un archivo.
3. Elige **Últimos 15 días** o **Últimos 30 días** para ver tus ingresos, gastos y balance recientes junto al presupuesto de referencia.
4. Opcionalmente, descarga e importa el CSV de ejemplo con **348 movimientos sintéticos** de doce meses. Explora categorías, filtra fechas y exporta la selección.
5. Importar el mismo conjunto de filas otra vez devuelve 409. El historial permite eliminar una importación; los registros manuales se eliminan individualmente desde la tabla.

## Presupuesto, registro diario y resúmenes

El cuestionario guarda un **perfil local individual**, con ingreso habitual mensual, quincenal o semanal y hasta 30 gastos principales expresados al mes. Estos valores son estimaciones: guardarlos o editarlos no crea transacciones ni modifica las registradas.

En los formularios, seleccionar **Otro** muestra un recuadro de información extra obligatorio, de hasta 500 caracteres. El servidor también exige esta descripción. Los detalles se conservan al recargar, aparecen en el historial y se incluyen en la exportación CSV.

El resumen usa la fecha actual de **Colombia (UTC-5)**: incluye hoy y los 14 o 29 días anteriores. Reúne movimientos manuales y CSV, excluye fechas futuras y no depende de los filtros del explorador. Sin ingresos registrados, muestra el balance pero no calcula un porcentaje de gasto sobre ingresos.

La referencia se prorratea con mes de 30 días, quincena de 15 y semana de 7; se redondea a dos decimales antes de calcular el balance planificado. Es una comparación con el presupuesto, no un calendario de cobros. Los gastos habituales no se descuentan otra vez del balance real.

Los ejemplos CSV cubren todo 2026; para el resumen reciente solo cuentan sus filas dentro de las fechas indicadas en pantalla. También puedes registrar movimientos con la fecha de hoy.

Al iniciar esta versión, la base anterior se migra automáticamente conservando importaciones, identificadores y movimientos. No borres `storage/gastos.db` para actualizar. Como precaución al reemplazar archivos del proyecto, conserva esa carpeta.

## Funciones

- Cuestionario de presupuesto editable y registro diario de ingresos y gastos.
- Información extra obligatoria para la categoría Otro en ambos formularios.
- Resúmenes móviles de 15/30 días y comparación con ingresos/gastos habituales.
- Importación CSV con comas o punto y coma; UTF-8 y BOM.
- Validación de columnas, campos, fechas reales, tipo y montos.
- Importación atómica: una fila inválida impide guardar todo el archivo.
- Límite de 2 MB y 10000 movimientos por archivo.
- Dinero con `Decimal`, persistido y enviado como texto para preservar precisión.
- Resumen, distribución por categoría, comparativa mensual y tabla paginada.
- Filtros combinables y exportación CSV; neutralización de fórmulas de hoja de cálculo.
- Interfaz responsive, sin librerías remotas, y controles con etiquetas accesibles.
- SQLite local e historial de importaciones con detección por hash del contenido normalizado.

## Contrato CSV

```csv
fecha,descripcion,categoria,tipo,monto
2026-11-01,Pago de trabajo,Trabajo,ingreso,1500000
2026-11-02,Supermercado,Alimentacion,gasto,120000
```

Los cinco campos mostrados son obligatorios. Fecha `AAAA-MM-DD`; tipo `ingreso` o `gasto`; monto mayor que cero, máximo `999999999999.99`, punto decimal y hasta dos decimales, sin separadores de miles. Encabezados toleran espacios exteriores y mayúsculas. Categorías distinguen mayúsculas. Descripción admite 300 caracteres y categoría 80. La columna opcional `detalle` admite 500 caracteres y se incluye al exportar. Los archivos iniciales de cinco columnas siguen siendo compatibles.

La interfaz muestra **COP**. El CSV no lleva moneda: utiliza únicamente COP y no mezcles monedas. Los datos de demostración son ficticios, generados con semilla 42. No constituyen experiencia empresarial ni datos financieros reales.

## Arquitectura

```text
Navegador (HTML/CSS/JS)
       ↓ HTTP / JSON / multipart
FastAPI · app/main.py
       ↓
CSV y cálculos · app/analysis.py
Presupuesto y validación de formularios · app/personal.py
       ↓
Persistencia SQLite · app/database.py
```

`POST /analyze` calcula sin guardar y conserva el endpoint de la primera versión. `POST /api/imports` valida y guarda. `GET /api/dashboard` devuelve resumen, series y una página de movimientos. `GET /api/export` exporta los mismos filtros. `GET /api/imports` y `DELETE /api/imports/{id}` gestionan el historial.

`GET/PUT /api/profile` consulta y actualiza el presupuesto. `POST /api/movements` registra un movimiento y `DELETE /api/movements/{id}` elimina únicamente registros manuales. `GET /api/summary?dias=15` o `dias=30` devuelve el resumen reciente y la referencia presupuestaria. Las tablas `profile` y `budget_expenses` guardan el cuestionario; `movements.origen` distingue CSV y registros manuales, que no dependen de una importación.

La base se crea en `storage/gastos.db`, excluida de Git. Puedes cambiar su ruta mediante la variable `GASTOS_DB`. Las consultas usan parámetros SQL. Las cadenas importadas se presentan con `textContent` en el navegador.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

**51 pruebas aprobadas**. Cubren los totales iniciales, precisión decimal, fechas inexistentes, valores no finitos, filas incompletas, codificación, filtros, paginación, duplicados, transacciones, exportación y eliminación. También cubren el cuestionario, Otro obligatorio, ingreso cero, límites inclusivos de 15/30 días, cambios de año, redondeo y migración de una base anterior. Las pruebas usan una base temporal; no modifican tus datos.

Se comprobó además el flujo real de formularios, persistencia tras recarga, exportación y eliminación en Edge automatizado, con vistas de escritorio (1440 px) y móvil (390 px), sin errores JavaScript ni desbordamiento horizontal de la página.

`requirements-lock.txt` registra el entorno exacto usado para validar esta entrega. `requirements.txt` contiene las dependencias directas. El lock fue generado en Windows/Python 3.14: verifica disponibilidad al usar otra plataforma.

## Ejecutar con Docker

```sh
docker build -t cuenta-clara .
docker run --rm -p 127.0.0.1:8000:8000 -v cuenta-clara-data:/app/storage cuenta-clara
```

La aplicación está diseñada para uso local individual. **No incluye autenticación, separación entre usuarios ni protección para publicación abierta.** No la expongas con datos personales. Para una demo pública, añade autenticación y límites por usuario o utiliza una instancia aislada con datos sintéticos. Docker se proporciona como configuración de despliegue; no fue ejecutado en esta entrega.

## Para tu portafolio

Descripción sugerida (ajústala a lo que hayas estudiado y puedas explicar):

> Aplicación de análisis financiero con Python, FastAPI y SQLite. Importa CSV con validación transaccional, calcula indicadores con precisión decimal y presenta filtros, gráficos y exportación. Incluye pruebas automatizadas y datos sintéticos reproducibles. Desarrollada con asistencia de IA.

### English summary

Cuenta Clara is a local-first financial analytics dashboard built with Python, FastAPI, SQLite and vanilla JavaScript. Users can set a recurring budget, log daily income and expenses with conditional Other details, and review rolling 15/30-day summaries against prorated budget estimates. CSV imports, filters, monthly charts and exports remain supported. Monetary calculations use Decimal. The demo contains 348 reproducible synthetic transactions, and 51 automated tests cover core behavior and database upgrades. Built with AI assistance; designed as a portfolio and learning project.

## Límites y siguientes pasos

- El hash evita reimportar el mismo archivo normalizado en el mismo orden; archivos parcialmente solapados pueden duplicar movimientos.
- Los cálculos recorren la selección en memoria. Para volúmenes grandes: agregación SQL usando centavos enteros, índices y medición de rendimiento.
- No hay cuentas, predicciones, sincronización bancaria ni tasas de cambio.
- El frontend es HTML/CSS/JS para ejecutar todo con un comando; migrarlo a Next.js es un ejercicio posterior.
- Siguientes entregas: frontend Next.js, carga mediante Pandas en Python de 64 bits y despliegue autenticado.

Estudia el recorrido y los ejercicios en [docs/GUIA_ESTUDIO.md](docs/GUIA_ESTUDIO.md).
