const $ = id => document.getElementById(id);
const labels = {ready:'Ответ готов',needs_clarification:'Требуется уточнение',no_grounds:'Ответ не найден',conflict:'Расхождение источников',error:'Техническая ошибка'};
async function api(path, options) { const r=await fetch(path,options); const data=await r.json(); if(!r.ok) throw Error(data.error || 'Ошибка соединения'); return data; }
function node(tag,text,parent) { const el=document.createElement(tag); el.textContent=text; if(parent)parent.append(el); return el; }
async function fragment(c) { $('source').showModal(); $('fragment').textContent='Загрузка…'; try {$('fragment').textContent=(await api('/api/fragment/'+encodeURIComponent(c.chunk_id))).text;}catch(e){$('fragment').textContent=e.message;} }
function render(a) {
 const box=$('result'); box.replaceChildren(); box.className=a.status;
 node('h2',labels[a.status] || a.status,box); if(a.trace)node('small',`Время обработки — ${a.trace.duration_ms} мс · Дата проверки — ${a.check_date}`,box);
 node('p',a.answer,box).className='answer';
 if(a.status==='needs_clarification'||a.status==='conflict') { const label=node('label','Уточните вопрос или дату проверки',box); label.htmlFor='clarification'; const input=node('input','',box);input.id='clarification';input.placeholder='Например, банк с универсальной лицензией';const b=node('button','Дополнить вопрос',box);b.onclick=()=>{if(input.value.trim())$('question').value+=' '+input.value.trim();$('question').focus();}; }
 if(a.citations?.length)node('h2',`Источники (${a.citations.length})`,box);
 for(const c of a.citations || []){const card=node('article','',box);node('strong',`${c.doc_id} · ${c.title} · редакция ${c.edition}`,card);node('blockquote',c.quote_text,card);node('p',[c.page_num?`Страница ${c.page_num}`:'',c.section_ref?`Пункт ${c.section_ref}`:''].filter(Boolean).join(' · '),card);node('button','Открыть фрагмент',card).onclick=()=>fragment(c);}
 if(a.trace){const details=node('details','',box);node('summary','Показать трассировку',details);node('pre',JSON.stringify({ ...a.trace, chunks:a.chunks },null,2),details);}
}
async function history(){try{const rows=await api('/api/history');const box=$('history-list');box.replaceChildren();for(const r of rows){const d=node('details','',box);node('summary',`${r.question} · ${r.check_date} · ${labels[r.status]||r.status}`,d);node('pre',JSON.stringify(r,null,2),d);}if(!rows.length)node('p','Запросов пока нет',box);}catch(e){$('history-list').textContent=e.message;}}
$('query').onsubmit=async e=>{e.preventDefault();$('submit').disabled=true;const box=$('result');box.className='processing';box.replaceChildren();node('h2','Обработка запроса',box);node('progress','',box);const timer=node('p','',box);const start=performance.now();const interval=setInterval(()=>timer.textContent=`Поиск и формирование ответа · ${((performance.now()-start)/1000).toFixed(1)} с`,100);try{const job=await api('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:$('question').value,check_date:$('date').value||null})});let a;do{await new Promise(r=>setTimeout(r,250));a=await api('/api/jobs/'+job.id);}while(a.status==='processing');render(a);history();}catch(err){render({status:'error',answer:err.message});}finally{clearInterval(interval);$('submit').disabled=false;}};
$('close').onclick=()=>$('source').close();$('history').ontoggle=()=>{if($('history').open)history();};api('/api/info').then(x=>$('version').textContent='Корпус '+x.version).catch(e=>$('version').textContent=e.message);
async function refreshVersion() {
 const info = await api('/api/info');
 $('version').textContent = 'Корпус ' + info.version;
}
$('index').onclick = async () => {
 const button = $('index');
 const status = $('index-status');
 button.disabled = true;
 const started = performance.now();
 status.textContent = 'Индексация документов…';
 const timer = setInterval(() => {
  status.textContent = `Индексация документов · ${((performance.now() - started) / 1000).toFixed(0)} с`;
 }, 1000);
 try {
  const job = await api('/api/index', {method: 'POST'});
  let result;
  do {
   await new Promise(resolve => setTimeout(resolve, 500));
   result = await api('/api/jobs/' + job.id);
  } while (result.status === 'processing');
  clearInterval(timer);
  if (result.status === 'error') {
   throw Error(result.error || result.report.errors.join('\n'));
  }
  const report = result.report;
  status.textContent = `Индекс готов. Обновлено документов — ${report.indexed_documents}, без изменений — ${report.skipped_unchanged}, фрагментов — ${report.total_chunks}.`;
  await refreshVersion();
 } catch (error) {
  status.textContent = 'Ошибка индексации. ' + error.message;
 } finally {
  clearInterval(timer);
  button.disabled = false;
 }
};
