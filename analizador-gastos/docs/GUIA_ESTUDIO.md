# Guía para estudiar Cuenta Clara

## Recorrido recomendado

1. Arranca la aplicación y usa los 348 movimientos de demostración. Anota los totales y filtra un solo mes.
2. Lee `app/analysis.py`: primero `parse_csv`, luego `summarize`. Son funciones sin dependencia de FastAPI o SQLite. Ejecuta las pruebas de precisión decimal.
3. Lee `app/main.py`: sigue `POST /analyze`, después `POST /api/imports`. Identifica dónde un error del dominio se convierte en una respuesta HTTP.
4. Lee `app/database.py`: revisa la conexión por petición, el contexto de transacción y `ON DELETE CASCADE`. Dibuja las cuatro tablas y sus relaciones. Observa por qué los registros manuales tienen `import_id` nulo y sobreviven a la eliminación de un CSV.
5. Lee `app/static/app.js`: sigue el evento submit, FormData, fetch, JSON y actualización del DOM. Compáralo con un formulario React.
6. Lee `tests/test_api.py`: comprende por qué cada prueba usa una base temporal y cómo se verifica que un archivo inválido no deja registros parciales.
7. Lee `app/personal.py`: compara los modelos Pydantic con un esquema de validación en TypeScript. Sigue la regla de Otro y el cálculo proporcional del presupuesto.
8. Sigue `GET /api/summary` y `tests/test_personal.py`: explica los límites inclusivos de fechas, el reloj de Colombia, el ingreso cero y la diferencia entre presupuesto y movimientos reales.

## Cómo se amplió el modelo de datos

La primera versión exigía que todo movimiento perteneciera a un CSV. La migración recrea la tabla dentro de una transacción, conserva sus identificadores y permite registros manuales sin importación. Una restricción comprueba que el origen y `import_id` sean coherentes. La prueba de migración parte del esquema antiguo, lo actualiza dos veces y verifica que eliminar un CSV conserve los registros manuales.

El cuestionario se guarda en `profile` y `budget_expenses`. Se actualiza en una sola transacción; editarlo no inserta movimientos. Así no sumamos el ingreso estimado como si ya hubiera sido cobrado ni descontamos un gasto habitual dos veces. El resumen muestra importes reales y una referencia calculada por separado.

El campo `detalle` existe en movimientos y gastos presupuestados. La interfaz lo muestra para Otro, pero la regla también está en el modelo del servidor: ocultar un campo no sustituye la validación de los datos.

## Decisiones que debes poder explicar

- ¿Por qué `Decimal('0.1')` y no `float`? ¿Por qué el JSON lleva cadenas?
- ¿Qué diferencia hay entre analizar y persistir?
- ¿Qué aporta una transacción si falla la última fila del CSV?
- ¿Por qué los valores de usuario se pasan como parámetros SQL?
- ¿Qué evita `textContent` frente a insertar HTML importado?
- ¿Qué detecta el checksum? ¿Por qué no elimina solapamientos parciales?
- ¿Qué hace `async` en el endpoint de carga? Los cálculos y SQLite siguen siendo síncronos: no lo confundas con paralelismo.
- ¿Por qué la paginación de la tabla no debe cambiar los totales de toda la selección?
- ¿Qué falta antes de ofrecer la aplicación a varios usuarios en Internet?

## Ejercicios por dificultad

### Cambios pequeños

- Añade un indicador de gasto promedio por movimiento de gasto (define cómo manejar cero gastos).
- Añade una categoría nueva al CSV y verifica que aparezca sin modificar el frontend.
- Añade una prueba para un encabezado duplicado y una fecha bisiesta válida.

### Cambios intermedios

- Permite ordenar por monto, sin ordenar cadenas como si fueran números.
- Añade un filtro por descripción. Usa parámetros SQL y prueba comillas en la búsqueda.
- Agrupa categorías ignorando mayúsculas y acentos; documenta qué ocurre con datos existentes.
- Separa el frontend en componentes Next.js y conserva los contratos HTTP.

### Cambios avanzados

- Migra montos de texto a centavos enteros y mueve las agregaciones a SQL. Escribe una migración y verifica equivalencia con las pruebas.
- Añade usuarios y asegura que nadie pueda consultar, exportar o borrar los datos de otro usuario.
- Define una política para archivos parcialmente repetidos: advertir, rechazar o deduplicar con confirmación. Escribe pruebas primero.
- Con Python de 64 bits, incorpora Pandas para análisis exploratorio separado y compara sus resultados con `summarize`.

## Guion para una entrevista

Explica en dos minutos el problema, el flujo CSV → validación → transacción → consulta → visualización y una decisión técnica. Muestra una importación inválida, el archivo válido y un filtro. Reconoce la asistencia de IA y describe una modificación que hayas implementado y probado por tu cuenta. No atribuyas al proyecto usuarios reales ni mejoras porcentuales sin evidencia.

## Cómo retomar sin asistencia

Elige un ejercicio, escribe el comportamiento esperado, implementa un cambio pequeño y ejecuta pytest. Si una prueba falla, lee el último error y reduce el caso antes de modificar varias partes. Guarda cada avance en un commit. No necesitas una suscripción para ejecutar el código, leer esta guía o usar Git.
