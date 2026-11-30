let page = 1;
let pending = 0;
let summaryPending = 0;
let summaryDays = 30;
let today = '';
let budgetSequence = 0;
const $ = (id) => document.getElementById(id);
const expenseCategories = ['Vivienda', 'Alimentacion', 'Transporte', 'Servicios', 'Salud', 'Educacion', 'Ocio', 'Deudas', 'Otro'];
const incomeCategories = ['Trabajo', 'Freelance', 'Ventas', 'Regalo', 'Otro'];
const labels = {Alimentacion: 'Alimentación', Educacion: 'Educación'};
const money = (value) => new Intl.NumberFormat('es-CO', {
  style: 'currency', currency: 'COP', maximumFractionDigits: 2,
}).format(Number(value));

function message(text, error = false, target = 'message') {
  $(target).textContent = text;
  $(target).className = 'form-message ' + (error ? 'error' : 'success');
}

function params() {
  const result = new URLSearchParams();
  for (const [key, value] of new FormData($('filters'))) if (value) result.set(key, value);
  return result;
}

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    if (Array.isArray(data.detail)) {
      throw new Error(data.detail.map(error => error.msg.replace(/^Value error, /, '')).join('. '));
    }
    throw new Error(typeof data.detail === 'string' ? data.detail : 'No se pudo completar la operación.');
  }
  return data;
}

function jsonRequest(method, body) {
  return {method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)};
}

function element(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = text;
  if (className) result.className = className;
  return result;
}

function categoryOptions(select, categories, selected) {
  const options = [...categories];
  if (selected && !options.includes(selected)) options.push(selected);
  select.replaceChildren(...options.map(value => new Option(labels[value] || value, value)));
  if (selected) select.value = selected;
}

function toggleOther(select, wrapper, input) {
  const other = select.value === 'Otro';
  wrapper.hidden = !other;
  input.required = other;
  input.disabled = !other;
  if (!other) input.value = '';
}

function updateBudgetTotal() {
  const total = [...document.querySelectorAll('.budget-amount')]
    .reduce((sum, input) => sum + (Number(input.value) || 0), 0);
  $('budget-total').textContent = `Gastos principales estimados: ${money(total)} al mes`;
}

function addBudgetRow(item = {}) {
  if ($('budget-rows').children.length >= 30) {
    message('Puedes registrar hasta 30 gastos principales.', true, 'profile-message');
    return;
  }
  const number = ++budgetSequence;
  const row = element('div', undefined, 'budget-row');
  const categoryLabel = element('label', 'Categoría');
  const category = element('select');
  category.className = 'budget-category';
  category.setAttribute('aria-label', `Categoría del gasto principal ${number}`);
  categoryOptions(category, expenseCategories, item.categoria);
  categoryLabel.append(category);
  const amountLabel = element('label', 'Monto mensual (COP)');
  const amount = element('input');
  Object.assign(amount, {type: 'number', min: '0.01', max: '999999999999.99', step: '0.01', required: true, value: item.monto || '', className: 'budget-amount'});
  amount.inputMode = 'decimal';
  amount.setAttribute('aria-label', `Monto mensual del gasto principal ${number}`);
  amount.addEventListener('input', updateBudgetTotal);
  amountLabel.append(amount);
  const remove = element('button', 'Quitar', 'secondary remove-budget');
  remove.type = 'button';
  remove.setAttribute('aria-label', `Quitar gasto principal ${number}`);
  remove.addEventListener('click', () => { row.remove(); updateBudgetTotal(); });
  const detailLabel = element('label', 'Información extra sobre “Otro”', 'budget-detail-wrap full-width');
  const detail = element('textarea');
  Object.assign(detail, {maxLength: 500, rows: 2, value: item.detalle || '', className: 'budget-detail'});
  detail.setAttribute('aria-label', `Información extra del gasto principal ${number}`);
  detailLabel.append(detail);
  category.addEventListener('change', () => toggleOther(category, detailLabel, detail));
  toggleOther(category, detailLabel, detail);
  row.append(categoryLabel, amountLabel, remove, detailLabel);
  $('budget-rows').append(row);
  updateBudgetTotal();
}

async function loadProfile() {
  try {
    const data = await request('/api/profile');
    $('budget-rows').replaceChildren();
    if (data.configurado) {
      $('profile-form').elements.ingreso_monto.value = data.ingreso_monto;
      $('profile-form').elements.ingreso_frecuencia.value = data.ingreso_frecuencia;
      data.gastos_principales.forEach(addBudgetRow);
      message('Tu presupuesto está guardado. Puedes actualizarlo aquí.', false, 'profile-message');
    } else {
      addBudgetRow();
    }
    updateBudgetTotal();
  } catch (error) { message(error.message, true, 'profile-message'); }
}

async function refreshSummary() {
  const ticket = ++summaryPending;
  try {
    const data = await request('/api/summary?dias=' + summaryDays);
    if (ticket !== summaryPending) return;
    today = data.hasta;
    $('movement-date').max = today;
    if (!$('movement-date').value) $('movement-date').value = today;
    $('period-dates').textContent = `Del ${data.desde} al ${data.hasta} · ${data.reales.total_movimientos} movimientos registrados`;
    $('period-income').textContent = money(data.reales.ingresos);
    $('period-expense').textContent = money(data.reales.gastos);
    $('period-balance').textContent = money(data.reales.balance);
    $('period-insight').textContent = data.porcentaje_ingresos_gastado === null
      ? 'Aún no registraste ingresos en este período. Añade los cobros recibidos para comparar tus gastos con tus ingresos.'
      : `Tus gastos representan el ${data.porcentaje_ingresos_gastado.replace('.', ',')} % de los ingresos que registraste en estos ${data.dias} días.`;
    $('reference').hidden = !data.referencia;
    $('reference-empty').hidden = Boolean(data.referencia);
    if (data.referencia) {
      $('expected-income').textContent = money(data.referencia.ingresos_periodo);
      $('expected-expense').textContent = money(data.referencia.gastos_principales_periodo);
      $('expected-balance').textContent = money(data.referencia.balance_planificado);
    }
    message('', false, 'summary-message');
  } catch (error) { message(error.message, true, 'summary-message'); }
}

async function deleteManual(row, button) {
  if (!confirm(`¿Eliminar el movimiento “${row.descripcion}” por ${money(row.monto)}?`)) return;
  button.disabled = true;
  try {
    await request('/api/movements/' + row.id, {method: 'DELETE'});
    page = 1;
    await refreshAll();
    message('Movimiento eliminado.');
  } catch (error) { message(error.message, true); button.disabled = false; }
}

async function refresh() {
  const ticket = ++pending;
  try {
    const query = params();
    query.set('page', page);
    const data = await request('/api/dashboard?' + query);
    if (ticket !== pending) return;
    $('income').textContent = money(data.ingresos);
    $('expense').textContent = money(data.gastos);
    $('balance').textContent = money(data.balance);
    $('count').textContent = data.total_movimientos;
    const selection = $('category').value;
    const categories = [...data.categorias];
    if (selection && !categories.includes(selection)) categories.push(selection);
    $('category').replaceChildren(new Option('Todas las categorías', ''), ...categories.map(value => new Option(labels[value] || value, value)));
    $('category').value = selection;
    $('export').href = '/api/export?' + params();
    $('rows').replaceChildren();
    for (const row of data.movimientos) {
      const tr = element('tr');
      const concept = element('td', row.descripcion, 'concept-cell');
      if (row.detalle) concept.append(element('small', row.detalle, 'movement-note'));
      const type = element('td');
      type.append(element('span', row.tipo, 'badge ' + row.tipo));
      const action = element('td');
      if (row.origen === 'manual') {
        const button = element('button', 'Eliminar', 'secondary small-button');
        button.type = 'button';
        button.setAttribute('aria-label', 'Eliminar movimiento: ' + row.descripcion);
        button.addEventListener('click', () => deleteManual(row, button));
        action.append(button);
      } else { action.textContent = 'CSV'; }
      tr.append(element('td', row.fecha), concept, element('td', labels[row.categoria] || row.categoria), type, element('td', money(row.monto), 'right'), action);
      $('rows').append(tr);
    }
    if (!data.movimientos.length) {
      const td = element('td', 'No hay movimientos para esta selección. Registra uno o importa un CSV.', 'empty');
      td.colSpan = 6;
      const tr = element('tr'); tr.append(td); $('rows').append(tr);
    }
    const pages = Math.max(1, Math.ceil(data.total_movimientos / data.page_size));
    $('page-info').textContent = `Página ${page} de ${pages}`;
    $('prev').disabled = page <= 1;
    $('next').disabled = page >= pages;
    $('categories').replaceChildren();
    for (const [name, amount] of Object.entries(data.gastos_por_categoria)) {
      const item = element('div', undefined, 'category');
      const label = element('div', undefined, 'category-label');
      label.append(element('span', labels[name] || name), element('strong', money(amount)));
      const track = element('div', undefined, 'track');
      const fill = element('div', undefined, 'fill');
      fill.style.width = (Number(amount) / Number(data.gastos) * 100) + '%';
      track.append(fill); item.append(label, track); $('categories').append(item);
    }
    if (!Object.keys(data.gastos_por_categoria).length) $('categories').append(element('p', 'Sin gastos en esta selección.', 'empty'));
    $('monthly').replaceChildren();
    const maximum = Math.max(1, ...data.por_mes.flatMap(month => [Number(month.ingresos), Number(month.gastos)]));
    for (const month of data.por_mes) {
      const group = element('div', undefined, 'month');
      const bars = element('div', undefined, 'bars');
      for (const key of ['ingresos', 'gastos']) {
        const bar = element('div', undefined, 'bar ' + (key === 'gastos' ? 'expense' : ''));
        bar.style.height = (Number(month[key]) / maximum * 150) + 'px';
        bar.title = `${key}: ${money(month[key])}`;
        bar.setAttribute('role', 'img'); bar.setAttribute('aria-label', `${month.mes}, ${bar.title}`);
        bars.append(bar);
      }
      group.append(bars, element('span', month.mes)); $('monthly').append(group);
    }
    if (!data.por_mes.length) $('monthly').append(element('p', 'Registra tus movimientos para descubrir su evolución.', 'empty'));
  } catch (error) { message(error.message, true); }
}

async function imports() {
  try {
    const data = await request('/api/imports');
    $('import-list').replaceChildren();
    for (const item of data) {
      const row = element('div', undefined, 'import-row');
      const name = element('div', item.filename);
      name.append(element('small', `${item.row_count} movimientos · ${item.created_at} UTC`));
      const button = element('button', 'Eliminar', 'secondary');
      button.type = 'button';
      button.addEventListener('click', async () => {
        if (!confirm(`¿Eliminar ${item.filename} y sus ${item.row_count} movimientos?`)) return;
        button.disabled = true;
        try {
          await request('/api/imports/' + item.id, {method: 'DELETE'});
          page = 1; await refreshAll(); message('Importación eliminada.');
        } catch (error) { message(error.message, true); button.disabled = false; }
      });
      row.append(name, button); $('import-list').append(row);
    }
    if (!data.length) $('import-list').append(element('p', 'Todavía no has importado archivos.', 'empty'));
  } catch (error) { message(error.message, true); }
}

function refreshAll() { return Promise.all([refresh(), refreshSummary(), imports()]); }

$('add-budget').addEventListener('click', () => addBudgetRow());
$('profile-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const expenses = [...document.querySelectorAll('.budget-row')].map(row => ({
    categoria: row.querySelector('.budget-category').value,
    monto: row.querySelector('.budget-amount').value,
    detalle: row.querySelector('.budget-detail').value,
  }));
  $('save-profile').disabled = true;
  message('Guardando presupuesto…', false, 'profile-message');
  try {
    await request('/api/profile', jsonRequest('PUT', {
      ingreso_monto: form.get('ingreso_monto'), ingreso_frecuencia: form.get('ingreso_frecuencia'), gastos_principales: expenses,
    }));
    await refreshSummary();
    message('Presupuesto guardado. Ya puedes compararlo con tu resumen.', false, 'profile-message');
  } catch (error) { message(error.message, true, 'profile-message'); }
  finally { $('save-profile').disabled = false; }
});

function movementCategories() {
  const previous = $('movement-category').value;
  const categories = $('movement-type').value === 'gasto' ? expenseCategories : incomeCategories;
  categoryOptions($('movement-category'), categories, categories.includes(previous) ? previous : undefined);
  toggleOther($('movement-category'), $('movement-detail-wrap'), $('movement-detail'));
}
$('movement-type').addEventListener('change', movementCategories);
$('movement-category').addEventListener('change', () => toggleOther($('movement-category'), $('movement-detail-wrap'), $('movement-detail')));
$('movement-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const body = Object.fromEntries(new FormData(event.currentTarget));
  body.detalle = body.detalle || '';
  $('save-movement').disabled = true;
  message('Guardando movimiento…', false, 'movement-message');
  try {
    await request('/api/movements', jsonRequest('POST', body));
    $('movement-form').reset(); movementCategories(); $('movement-date').value = today;
    page = 1; await refreshAll();
    message('Movimiento guardado. Ya aparece en tu resumen y en el historial.', false, 'movement-message');
  } catch (error) { message(error.message, true, 'movement-message'); }
  finally { $('save-movement').disabled = false; }
});

document.querySelectorAll('[data-days]').forEach(button => button.addEventListener('click', () => {
  summaryDays = Number(button.dataset.days);
  document.querySelectorAll('[data-days]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
  refreshSummary();
}));

$('upload-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = $('file').files[0];
  if (!file) return;
  if (file.size > 2 * 1024 * 1024) { message('El archivo supera los 2 MB.', true, 'upload-message'); return; }
  const body = new FormData(); body.append('file', file);
  $('upload-button').disabled = true; message('Validando e importando…', false, 'upload-message');
  try {
    const data = await request('/api/imports', {method: 'POST', body});
    $('filters').reset(); page = 1; await refreshAll();
    message(`${data.total_movimientos} movimientos importados correctamente.`, false, 'upload-message');
    $('upload-form').reset();
  } catch (error) { message(error.message, true, 'upload-message'); }
  finally { $('upload-button').disabled = false; }
});
$('filters').addEventListener('submit', event => { event.preventDefault(); page = 1; refresh(); });
$('filters').addEventListener('reset', () => { page = 1; setTimeout(refresh, 0); });
$('prev').addEventListener('click', () => { page--; refresh(); });
$('next').addEventListener('click', () => { page++; refresh(); });
movementCategories(); loadProfile(); refreshAll();
