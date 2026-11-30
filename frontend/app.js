const $ = id => document.getElementById(id);
const labels = {ready:'Ответ готов',needs_clarification:'Требуется уточнение',no_grounds:'Ответ не найден',conflict:'Расхождение источников',error:'Техническая ошибка'};
async function api(path, options) { const r=await fetch(path,options); const data=await r.json(); if(!r.ok) throw Error(data.error || 'Ошибка соединения'); return data; }
function node(tag,text,parent) { const el=document.createElement(tag); el.textContent=text; if(parent)parent.append(el); return el; }
function fragment(c) { window.open('/api/document/'+encodeURIComponent(c.doc_id)+(c.page_num?'#page='+c.page_num:''),'_blank','noopener'); }
function render(a) {
 const box=$('result'); box.replaceChildren(); box.className=a.status;
 node('h2',labels[a.status] || a.status,box); if(a.trace)node('small',`Время обработки — ${a.trace.duration_ms} мс · Дата проверки — ${a.check_date}`,box);
 node('p',a.answer,box).className='answer';
 if(a.status==='needs_clarification'||a.status==='conflict') { const label=node('label','Уточните вопрос или дату проверки',box); label.htmlFor='clarification'; const input=node('input','',box);input.id='clarification';input.placeholder='Например, банк с универсальной лицензией';const b=node('button','Дополнить вопрос',box);b.onclick=()=>{if(input.value.trim())$('question').value+=' '+input.value.trim();$('question').focus();}; }
 if(a.citations?.length)node('h2',`Источники (${a.citations.length})`,box);
 for(const c of a.citations || []){const card=node('article','',box);node('strong',`${c.doc_id} · ${c.title} · редакция ${c.edition}`,card);node('small',c.source_org === 'Учебный пример' ? 'Учебный пример · синтетический документ' : (c.source_org || ''),card);node('p',c.filename || c.file_path.split(/[\\/]/).pop(),card);node('blockquote',c.quote_text,card);node('p',[c.page_num?`Страница ${c.page_num}`:'',c.section_ref?`Пункт ${c.section_ref}`:''].filter(Boolean).join(' · '),card);node('button','Открыть документ',card).onclick=()=>fragment(c);}
 const actions=node('div','',box);actions.className='actions';
 const text=[a.trace?.question||'',a.answer,...(a.citations||[]).map(c=>c.title+' · '+c.edition+'\n'+c.quote_text)].join('\n\n');
 node('button','Сохранить ответ',actions).onclick=()=>download(text,'ответ.txt','text/plain');
 const copy=node('button','Копировать',actions);copy.onclick=async()=>{try{await navigator.clipboard.writeText(text);copy.textContent='Скопировано';}catch{copy.textContent='Копирование недоступно';}};
 node('button','Новый поиск',actions).onclick=()=>{$('question').value='';box.replaceChildren(node('p','Задайте новый вопрос.'));$('question').focus();};
}

let historyRows=[];
function download(text,name,type){
 const url=URL.createObjectURL(new Blob([text],{type}));
 const link=node('a','');link.href=url;link.download=name;link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}
async function details(id){
 $('source').showModal();$('fragment').textContent='Загрузка…';
 try{$('fragment').textContent=JSON.stringify(await api('/api/history/'+id),null,2);}
 catch(e){$('fragment').textContent=e.message;}
}
async function history(){
 try{
  historyRows=await api('/api/history');const box=$('history-list');box.replaceChildren();
  const wrap=node('div','',box);wrap.className='table-wrap';
  const table=node('table','',wrap);const header=node('tr','',node('thead','',table));
  for(const title of ['№','Вопрос','Дата','Статус','Время','Действия'])node('th',title,header);
  const body=node('tbody','',table);
  historyRows.forEach((r,i)=>{
   const row=node('tr','',body);
   for(const value of [i+1,r.question,r.check_date,labels[r.status]||r.status,(r.duration_ms/1000).toFixed(2)+' сек'])node('td',value,row);
   node('button','Детали',node('td','',row)).onclick=()=>details(r.trace_id);
  });
  if(!historyRows.length)node('p','Запросов пока нет',box);
  const actions=node('div','',box);actions.className='actions';
  node('button','Очистить историю',actions).onclick=async()=>{
   if(!confirm('Удалить завершённые запросы и их трассировки?'))return;
   try{await api('/api/history/clear',{method:'POST'});history();}catch(e){alert(e.message);}
  };
  node('button','Экспорт в CSV',actions).onclick=()=>{
   const rows=[['Вопрос','Дата','Статус','Время, мс'],...historyRows.map(r=>[r.question,r.check_date,r.status,r.duration_ms])];
   const escape=v=>'"'+String(v).replace(/^[=+@-]/,"'").replaceAll('"','""')+'"';
   download('\uFEFF'+rows.map(r=>r.map(escape).join(';')).join('\r\n'),'история.csv','text/csv;charset=utf-8');
  };
 }catch(e){$('history-list').textContent=e.message;}
}
$('query').onsubmit=async e=>{e.preventDefault();$('submit').disabled=true;const box=$('result');box.className='processing';box.replaceChildren();node('h2','Обработка запроса',box);node('progress','',box);const timer=node('p','',box);const start=performance.now();const interval=setInterval(()=>timer.textContent=`Поиск и формирование ответа · ${((performance.now()-start)/1000).toFixed(1)} с`,100);try{const job=await api('/api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:$('question').value,check_date:$('date').value||null})});let a;do{await new Promise(r=>setTimeout(r,250));a=await api('/api/jobs/'+job.id);}while(a.status==='processing');render(a);history();}catch(err){render({status:'error',answer:err.message});}finally{clearInterval(interval);$('submit').disabled=false;}};
$('close').onclick=()=>$('source').close();$('history').ontoggle=()=>{if($('history').open)history();};refreshVersion().catch(e=>$('version').textContent=e.message);
async function refreshVersion() {
 const info = await api('/api/info');
 $('version').textContent = 'корпус ' + info.version;
 $('system').textContent = info.ready ? '● Система готова' : 'Требуется индексация';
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
async function loadDemoQuestions() {
 try {
  const questions = await api('/demo_questions.json');
  for (const demo of questions) {
   const button = node('button', '', $('demo-questions'));
   button.type = 'button';
   button.className = 'demo-question';
   node('span', demo.question, button);
   node('small', `${demo.doc}.pdf · стр. ${demo.location} · дата проверки ${demo.check_date}`, button);
   button.onclick = () => {
    $('question').value = demo.question;
    $('date').value = demo.check_date;
    $('demo-status').textContent = 'Вопрос и дата подставлены. Нажмите «Найти ответ».';
    $('question').focus();
   };
  }
 } catch (error) {
  $('demo-status').textContent = 'Не удалось загрузить демо-вопросы. ' + error.message;
 }
}
loadDemoQuestions();
