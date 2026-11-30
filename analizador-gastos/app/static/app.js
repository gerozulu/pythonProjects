let page = 1;
let pending = 0;
const $ = (id) => document.getElementById(id);
const money = (value) => new Intl.NumberFormat('es-CO', {style:'currency', currency:'COP', maximumFractionDigits:2}).format(Number(value));
function message(text, error=false) { $('message').textContent=text; $('message').className=error?'error':'success'; }
function params() { const p=new URLSearchParams(); for(const [key,value] of new FormData($('filters'))) if(value) p.set(key,value); return p; }
async function request(url, options) { const response=await fetch(url, options); const data=await response.json(); if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'Revisa los filtros o el formato del archivo.'); return data; }
function element(tag, text, className) { const e=document.createElement(tag); if(text!==undefined)e.textContent=text; if(className)e.className=className; return e; }
async function refresh() {
 const ticket=++pending;
 try {
  const p=params(); p.set('page',page);
  const data=await request('/api/dashboard?'+p);
  if(ticket!==pending)return;
  $('income').textContent=money(data.ingresos); $('expense').textContent=money(data.gastos); $('balance').textContent=money(data.balance); $('count').textContent=data.total_movimientos;
  const selection=$('category').value; $('category').replaceChildren(new Option('Todas las categorías',''),...data.categorias.map(c=>new Option(c,c))); $('category').value=selection;
  $('export').href='/api/export?'+params();
  $('rows').replaceChildren();
  for(const row of data.movimientos) { const tr=element('tr'); for(const field of ['fecha','descripcion','categoria'])tr.append(element('td',row[field])); const type=element('td'); type.append(element('span',row.tipo,'badge '+row.tipo)); tr.append(type,element('td',money(row.monto),'right')); $('rows').append(tr); }
  if(!data.movimientos.length){const td=element('td','No hay movimientos para esta selección. Importa el CSV de ejemplo para empezar.','empty');td.colSpan=5;const tr=element('tr');tr.append(td);$('rows').append(tr);}
  const pages=Math.max(1,Math.ceil(data.total_movimientos/data.page_size)); $('page-info').textContent=`Página ${page} de ${pages}`; $('prev').disabled=page<=1; $('next').disabled=page>=pages;
  $('categories').replaceChildren();
  for(const [name,amount] of Object.entries(data.gastos_por_categoria)) { const item=element('div',undefined,'category'); const label=element('div',undefined,'category-label');label.append(element('span',name),element('strong',money(amount)));const track=element('div',undefined,'track');const fill=element('div',undefined,'fill');fill.style.width=(Number(amount)/Number(data.gastos)*100)+'%';track.append(fill);item.append(label,track);$('categories').append(item);}
  if(!Object.keys(data.gastos_por_categoria).length)$('categories').append(element('p','Sin gastos en este período.','empty'));
  $('monthly').replaceChildren();
  const maximum=Math.max(1,...data.por_mes.flatMap(m=>[Number(m.ingresos),Number(m.gastos)]));
  for(const month of data.por_mes){const group=element('div',undefined,'month');const bars=element('div',undefined,'bars');for(const key of ['ingresos','gastos']){const bar=element('div',undefined,'bar '+(key==='gastos'?'expense':''));bar.style.height=(Number(month[key])/maximum*150)+'px';bar.title=`${key}: ${money(month[key])}`;bar.setAttribute('role','img');bar.setAttribute('aria-label',`${month.mes}, ${bar.title}`);bars.append(bar);}group.append(bars,element('span',month.mes));$('monthly').append(group);}
  if(!data.por_mes.length)$('monthly').append(element('p','Importa tus movimientos para descubrir su evolución.','empty'));
 } catch(error){message(error.message,true);}
}
async function imports(){try{const data=await request('/api/imports');$('import-list').replaceChildren();for(const item of data){const row=element('div',undefined,'import-row');const name=element('div',item.filename);name.append(element('small',`${item.row_count} movimientos · ${item.created_at} UTC`));const button=element('button','Eliminar','secondary');button.addEventListener('click',async()=>{if(!confirm(`¿Eliminar ${item.filename} y sus ${item.row_count} movimientos?`))return;button.disabled=true;try{await request('/api/imports/'+item.id,{method:'DELETE'});page=1;await Promise.all([refresh(),imports()]);message('Importación eliminada.');}catch(error){message(error.message,true);button.disabled=false;}});row.append(name,button);$('import-list').append(row);}if(!data.length)$('import-list').append(element('p','Todavía no has importado archivos.','empty'));}catch(error){message(error.message,true);}}
$('upload-form').addEventListener('submit',async(event)=>{event.preventDefault();const file=$('file').files[0];if(!file)return;if(file.size>2*1024*1024){message('El archivo supera los 2 MB.',true);return;}const body=new FormData();body.append('file',file);$('upload-button').disabled=true;message('Validando e importando…');try{const data=await request('/api/imports',{method:'POST',body});$('filters').reset();page=1;await Promise.all([refresh(),imports()]);message(`${data.total_movimientos} movimientos importados correctamente.`);$('upload-form').reset();}catch(error){message(error.message,true);}finally{$('upload-button').disabled=false;}});
$('filters').addEventListener('submit',e=>{e.preventDefault();page=1;refresh();});$('filters').addEventListener('reset',()=>{page=1;setTimeout(refresh,0);});$('prev').addEventListener('click',()=>{page--;refresh();});$('next').addEventListener('click',()=>{page++;refresh();});
refresh();imports();
