const escapeHtml = input => String(input??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const fmt = num => num.toLocaleString('ru-RU').replace(/\u00a0/g,' ')
const months = ['янв','фев','мар','апр','мая','июн','июл','авг','сен','окт','ноя','дек']
const dayLabel = day => Number(day.slice(8,10))+' '+months[Number(day.slice(5,7))-1]
const shortDate = day => day.slice(8,10)+'.'+day.slice(5,7)
const dateLabel = day => shortDate(day)+'.'+day.slice(0,4)
const timeOf = r => r.stamp.slice(11)
const byRisk = (a,b) => b.score-a.score || a.stamp.localeCompare(b.stamp)
const titles = {overview:'Обзор',transfers:'Операции',routes:'Цепочки',accounts:'Счета',bookmark:'Отмеченные',data:'Данные'}
const pageSize = 15
const plural=(n,one,few,many)=>n%100>=11&&n%100<=14?many:n%10===1?one:n%10>=2&&n%10<=4?few:many
const pointsLabel=n=>plural(n,'балл','балла','баллов')
function elapsedTime(first,last) {
  const seconds=(Date.parse(last.stamp.replace(' ','T')+'Z')-Date.parse(first.stamp.replace(' ','T')+'Z'))/1000
  return [Math.floor(seconds/3600), Math.floor(seconds/60)%60, seconds%60].map(n=>String(n).padStart(2,'0')).join(':')
}
function selectField(name, label, options, value,caption=false) {
  return `<label class="select-field">${caption?`<span>${label}</span>`:''}<select data-field="${name}" aria-label="${label}">${options.map(([id,caption])=>`<option ${String(value)===String(id)?'selected':''} value="${escapeHtml(id)}">${escapeHtml(caption)}</option>`).join('')}</select>${icon('down',16)}</label>`
}
function score(r,full=false) {
  return `<span class="score ${palette[levels.indexOf(r.level)]}"><b>${r.score}${full?'<small> / 100</small>':''}</b>${r.level}</span>`
}
function pair(r) {
  return `<span class="pair"><span>${escapeHtml(r.a)}</span>${icon('arrow',16)}<span>${escapeHtml(r.b)}</span></span>`
}
function search(value, placeholder) {
  return `<label class="search">${icon('search',18)}<input type="search" value="${escapeHtml(value)}" data-query aria-label="${placeholder}" placeholder="${placeholder}" autocomplete="off"></label>`
}
function empty(message) {
  return `<div class="empty">${message}</div>`
}
function button(label, action, style='', glyph='') {
  return `<button type="button" class="btn ${style}" data-do="${action}">${glyph?icon(glyph,18):''}${label}</button>`
}
function interval(prev,r) {
  if(!prev) return 'Начало маршрута'
  const seconds=(Date.parse(r.stamp.replace(' ','T')+'Z')-Date.parse(prev.stamp.replace(' ','T')+'Z'))/1000
  const mm=Math.floor(seconds/60)%60
  const pct=(100*Number(r.minor)/Number(prev.minor)).toFixed(1).replace('.',',')
  return '+'+(seconds>=3600?Math.floor(seconds/3600)+' ч ':'')+mm+' мин '+String(seconds%60).padStart(2,'0')+' с · '+pct+'%'
}

export default function render({parentElement,data,setTriggerValue,desktop=false}) {
  const root=parentElement.querySelector('.workspace')
  const stateOwner=parentElement.host||parentElement
  // Streamlit can render again in the same shadow root after a modal closes.
  // Release the previous listeners even if its unmount callback is delayed.
  stateOwner.disposeTrace?.()
  const exportURL=URL.createObjectURL(new Blob([data.csv], {type:'text/csv;charset=utf-8'}))
  const E=escapeHtml
  const q=selector=>root.querySelector(selector)
  const controller=new AbortController()
  const on=(target,event,fn)=>target.addEventListener(event,fn,{signal:controller.signal})
  const rows=data.tx.map((r,index)=>({...r,index,day:r.stamp.slice(0,10)}))
  const ranked=[...rows].sort(byRisk)
  const accountRows=data.accounts.map((a,index)=>({...a,index}))
  const accounts=[...accountRows].sort((a,b)=>b.score-a.score)
  const ids=new Map(rows.map(r=>[r.id,r]))
  const accountMap=new Map(accounts.map(a=>[a.id,a]))
  const routes=data.routes.map((route,i)=>({...route,i,legs:route.ids.map(id=>ids.get(id))}))
  const routeIndex=new Map()
  for(const r of routes) for(const id of r.ids) if(!routeIndex.has(id)) routeIndex.set(id,r.i)
  const start=rows[0]?.day,end=rows.at(-1)?.day
  const filters={query:'',onlyRaised:false,risk:-1,gap:'',page:0,order:'risk'}
  const fresh={revision:data.revision,tab:'overview',volume:true,marked:new Set(),reviews:new Map(),audit:[],group:null,manual:false,
    from:start,to:end,route:0,account:null,direction:'in',...filters}
  const s=stateOwner.traceView?.revision===data.revision?stateOwner.traceView:fresh
  stateOwner.traceView=s
  const send=cmd=>{
    const option=dialog?.open?dialog.querySelector('[data-pilot]'):q('[data-pilot]')
    if(option?.checked&&['open','upload','example','sample','templateOpen'].includes(cmd.type))cmd.experimental=true
    setTriggerValue("request",cmd)
  }
  const pilotChoice=`<label class="pilot-option"><input type="checkbox" data-pilot><span>Экспериментальная нейросеть<small>Отдельно оценит каждый перевод и сможет повысить его приоритет. Для конкурса оставьте выключенной.</small></span></label>`
  const exportName=data.experimental?'pilot-results.csv':'results.csv' 
  const night=stateOwner.night??desktop
  root.classList.toggle('night',night)
  root.classList.toggle('desktop',desktop)
  const themeBtn=()=>`<button class="circle theme" data-do="theme" aria-label="${root.classList.contains('night')?'Светлая тема':'Тёмная тема'}" title="Сменить тему">${icon(root.classList.contains('night')?'sun':'moon',19)}</button>`
  const exportBtn=()=>desktop?button('Скачать оценки','nativeExport','primary','download'):
    `<a href="${exportURL}" download="${exportName}" class="btn primary" title="Все операции, включая скрытые фильтром">${icon('download',18)} Скачать оценки</a>`
  let stopRoute, bins=[], lastFocus=null
  const periodRows = () => ranked.filter(r=>r.day>=s.from && r.day<=s.to)
  const inPeriod=()=>s.from!==start||s.to!==end
  const matches=(value,term)=>value.toLowerCase().includes(term)
  const journal=E(data.source)+(data.experimental?' · Экспериментальная сеть':'')
  const tierOptions=[[-1,'Все уровни'],...levels.map((lv,i)=>[i,lv+' '+limits[i]])]
  const drawNav=()=>Object.entries(titles).map(([id,title])=>`
    <button type="button" data-nav="${id}" title="${title}" aria-label="${title}${id==='bookmark'&&countTracked()?' '+countTracked():''}" ${id===s.tab?'aria-current="page"':''}>
    ${icon(id)}<span>${title}</span>${id==='bookmark'&&countTracked()?`<b>${countTracked()}</b>`:''}</button>`).join('')
  const logo=`<button class="brand" data-nav="overview" aria-label="TRACE Lite, обзор">${brand}</button>`
  const blank=rows.length===0
  const welcome=`<main class="welcome"><header><div class="brand">${brand}</div>${themeBtn()}</header>
    <section><div class="intro-icon">${icon('upload',28)}</div>
    <h1>Загрузите журнал переводов</h1>
    <p>Выберите CSV с синтетическими данными. TRACE Lite сравнит суммы с историей отправителей и покажет связанные переводы.</p>
    ${pilotChoice}
    <div class="stack">${button('Загрузить CSV','nativeOpen' ,'primary','upload')}${button('Открыть демо','nativeExample','minor')}</div>
    <footer>До 5 МБ · суммы в тенге <button class="text-link" data-do="upload">Шаблоны CSV</button></footer>
    </section></main>`
  root.innerHTML=blank?welcome+'<dialog class="sheet" aria-labelledby="sheet-title"></dialog>':`<div class="shell">
    <header class="topline"><slot name="topbar">
      <div class="fallback">
        ${logo}<nav aria-label="Разделы">${drawNav()}</nav>
        ${data.publicDemo?'':button('Загрузить CSV','upload','minor','upload')}${themeBtn()}
        <button class="circle" data-do="help" aria-label="Как читать оценки">${icon('help')}</button>
      </div>
    </slot></header>
    <section class="main">
      <div class="heading-bar"></div><div class="content"></div>
    </section>
  </div><dialog class="sheet" aria-labelledby="sheet-title"></dialog>`
  let chrome
  if(!blank && globalThis.TraceGlass && parentElement.host) {
    const mount=document.createElement('div')
    mount.slot='topbar'
    parentElement.host.append(mount)
    chrome=globalThis.TraceGlass(mount,{
      go:id=>go(id,id==='overview'||id==='bookmark'?{from:start,to:end}:{}),
      upload:()=>desktop?chooseJournal():send({type:'upload'}),
      help:showHelp,theme:toggleTheme
    })
  }
  function updateChrome() {
    if(blank)return
    q('nav').innerHTML=drawNav()
    chrome?.update({tab:s.tab,dark:root.classList.contains('night'),marked:countTracked(),publicDemo:data.publicDemo,titles,paths,brand})
  }
  function toggleTheme() {
    stateOwner.night=root.classList.toggle('night')
    root.querySelectorAll('.theme').forEach(b=>b.outerHTML=themeBtn())
    updateChrome()
    if(desktop) {
      document.documentElement.style.colorScheme=stateOwner.night?'dark':'light'
      send({type:'theme',dark:stateOwner.night})
    }
  }
  const dialog = q('dialog')
  let graphMount=null
  function clearNetwork(){
    if(!graphMount) return
    window.Plotly?.purge(graphMount)
    graphMount.remove()
    graphMount=null
  }
  function openSheet(title,body,kind=''){
    if(!dialog.open) lastFocus=parentElement.activeElement||document.activeElement
    clearNetwork()
    dialog.className='sheet '+kind
    dialog.innerHTML=`<div class="sheet-head"><h2 id="sheet-title">${title}</h2><button class="circle" data-do="close" aria-label="Закрыть">${icon('close')}</button></div>${body}`
    if(!dialog.open) dialog.showModal()
    dialog.scrollTop=0
    dialog.querySelector('button').focus({preventScroll:true})
  }
  function closeSheet(){
    if(dialog.open) dialog.close()
    if(lastFocus?.isConnected) lastFocus.focus({preventScroll:true})
    lastFocus=null
  }
  function showHelp(){
    openSheet('Как читать оценки',`<div class="prose">
      <p>${data.publicDemo?'Демо содержит только заранее обработанный конкурсный пример. Решения видны лишь в этой вкладке.':'Используйте только синтетические переводы. При смене журнала решения сеанса сбрасываются.'}</p>
      <h3>Приоритет проверки</h3>
      <p>0–39 баллов — низкий, 40–69 — средний, от 70 — высокий. Решение принимает аналитик. Автоматических блокировок нет.</p>
      <h3>Операции и счета</h3>
      <p>Балл показывает приоритет проверки. Вероятность мошенничества по этим данным неизвестна. При оценке доступны только текущий перевод и более ранние события.</p>
      <p>Для счёта берётся наибольший вклад за весь журнал. Входящий платёж даёт 60% своих баллов, при сборе у получателя учитывается весь балл.</p>
      <h3>Время между операциями</h3><p>В списке показано время до ближайшей предыдущей связанной операции в пределах часа. В карточке можно посмотреть направление и перейти к этому переводу.</p><h3>Цепочки</h3>
      <p>На схеме видны и последующие шаги. Совпадение не доказывает происхождение денег.</p>
      <p>Законный сбор или возврат долга может вызвать тревогу. Медленный транзит или дробление можно пропустить. Разметки жюри нет.</p>
      <h3>Экспорт</h3>
      <p>«Скачать оценки» сохраняет все операции в ${exportName} независимо от фильтров. Отметки действуют до смены файла или перезагрузки.</p>
    </div>`)
  }
  function header(){
    const withPeriod=['overview','transfers','bookmark'].includes(s.tab)
    const list=withPeriod?periodRows():ranked
    const nAccounts=withPeriod?new Set(list.flatMap(r=>[r.a,r.b])).size:accounts.length
    const caption=s.tab==='overview'?`Операций ${fmt(list.length)}<span></span>Счетов ${fmt(nAccounts)}<span></span>${journal}<span></span>Синтетические данные`:
      s.tab==='routes'?`Найдено маршрутов ${routes.length}`:
      s.tab==='accounts'?`Всего счетов ${fmt(nAccounts)}`:s.tab==='data'?journal:s.tab==='bookmark'?'Отметки хранятся в этом сеансе':journal
    const sameYear=s.from.slice(0,4)===s.to.slice(0,4)
    const range=s.from===s.to?dayLabel(s.from)+' '+s.from.slice(0,4):
      dayLabel(s.from)+(sameYear?'':' '+s.from.slice(0,4))+' – '+dayLabel(s.to)+' '+s.to.slice(0,4)
    q('.heading-bar').innerHTML=`
      <div class="context"><h1 tabindex="-1">${titles[s.tab]}</h1><div class="meta">${caption}</div></div>
      <div class="actions">
      ${withPeriod?button(E(range),'dates','period'+(inPeriod()?' filtered':''),'date'):''}
      ${data.publicDemo&&s.tab==='overview'?`<a class="btn minor" href="${data.experimental?'?mode=standard':'?mode=pilot'}" target="_blank" rel="noopener">${data.experimental?'Конкурсный режим':'Экспериментальная сеть'} ↗</a>`:''}
      ${exportBtn()}</div>`
    updateChrome()
  }
  function dates(){
    openSheet('Период',`<form class="period-form">
      <label>С<input type="date" name="from" required value="${s.from}" min="${start}" max="${end}"></label>
      <label>По<input type="date" name="to" required value="${s.to}" min="${start}" max="${end}"></label>
      <p role="alert"></p>${button('Весь журнал','resetDates','minor')}<button class="btn primary" type="submit">Применить</button>
    </form>`,'calendar')
  }
  function pager(length) {
    const pages = Math.ceil(length/pageSize)
    if(pages<=1) return ''
    return `<div class="pager"><span>${fmt(s.page*pageSize+1)}–${fmt(Math.min(length,(s.page+1)*pageSize))} из ${fmt(length)}</span>
      <button class="circle" data-do="prev" aria-label="Предыдущая страница" ${!s.page?'disabled':''}>${icon('left')}</button>
      <button class="circle" data-do="next" aria-label="Следующая страница" ${s.page+1>=pages?'disabled':''}>${icon('right')}</button></div>`
  }
  function transferList(list,mode='full') {
    if(!list.length) return empty(s.tab==='bookmark'&&!countTracked()?'Здесь появятся операции, которые вы отметите для проверки.':'Нет операций по этим условиям. Попробуйте другой период или фильтр.')
    const short=mode==='top',raw=mode==='raw',small=mode==='mini'
    const shown=short?list.slice(0,6):small?list:list.slice(s.page*pageSize,s.page*pageSize+pageSize)
    const labels=['ID','Дата и время','Откуда → куда','Сумма',raw?'Канал и город':'Интервал, мин:с','Риск · из 100']
    return `<div class="rows ${mode}" role="list" aria-label="Список операций">
      <div class="grid-row names" aria-hidden="true">${labels.map(l=>`<span>${l}</span>`).join('')}<span></span></div>
      ${shown.map(r=>`
      <button class="grid-row" data-tx="${r.index}" aria-label="Операция ${E(r.id)}, ${E(r.amount)}, ${r.score} ${pointsLabel(r.score)}, ${r.level} ${status(r)}">
        <span class="tid">${s.marked.has(r.id)?icon('bookmark',14):''}${E(r.id)}${status(r)?`<small>${status(r)}</small>`:''}</span>
        <time>${shortDate(r.day)}<small>${timeOf(r)}</small></time>
        ${pair(r)}
        <strong class="num">${E(r.amount)}</strong>
        <span class="tag">${raw?E([r.channel,r.city].filter(v=>v!=='—').join(' · ')||[r.bankFrom,r.bankTo].filter(Boolean).join(' → ')||'—'):nearTime(r)}</span>
        ${score(r)}${icon('right',16)}
      </button>`).join('')}</div>${short||small?'':pager(list.length)}`
  }
  function summary(){
    const list=periodRows()
    const total=inPeriod()?moneyMinor(list.reduce((a,r)=>a+BigInt(r.minor),0n)):data.total
    bins=bucketize(list,s.from,s.to)
    return `<div class="summary">
      <section class="glass distribution-card">
        <h2>Уровни риска</h2>${riskChart(list)}
      </section>
      <section class="glass activity">
        <div class="chart-head">
          <div><h2>${s.volume?'Оборот':'Операции'}</h2>
          <strong>${s.volume?E(total):fmt(list.length)}</strong></div>
          <div class="switch" role="group" aria-label="Показатель графика">
            <button data-do="volume" aria-pressed="${s.volume}">Сумма</button>
            <button data-do="count" aria-pressed="${!s.volume}">Число</button>
          </div>
        </div>
        <div class="chart">${dailyChart(bins,s.volume)}</div>
      </section>

    </div>
    <section class="glass listing">
      <div class="list-head"><h2>Очередь проверки</h2>${button('Все операции '+icon('right',16),'all','text-link')}</div>
      ${transferList(list,'top')}
    </section>`
  }
  function filtered(){
    const term=s.query.trim().toLowerCase()
    let list=(s.tab==='data'?rows:periodRows()).filter(r=>
      (!s.onlyRaised||r.pilot>r.standard)&&(s.tab!=='bookmark'||tracked(r))&&(!term||[r.id,r.a,r.b,r.bankFrom,r.bankTo].some(v=>matches(v,term)))&&
      (s.risk<0||r.level===levels[s.risk])&&(!s.gap||r.related.some(l=>l.seconds<=Number(s.gap))))
    if(s.order==='new') list.sort((a,b)=>b.stamp.localeCompare(a.stamp))
    if(s.order==='money') list.sort((a,b)=>Number(BigInt(b.minor)-BigInt(a.minor)))
    if(s.order==='old') list.sort((a,b)=>a.stamp.localeCompare(b.stamp))
    return list
  }
  const decisions={flag:'Мошенник',unflag:'Снять метку',freeze:'Заморозить',reject:'Отклонить',clear:'Снять решение'}
  const status=r=>{
    const v=s.reviews.get(r.id)
    return [v?.flag?'Мошенник':'',v?.action==='freeze'?'Заморожена':v?.action==='reject'?'Отклонена':''].filter(Boolean).join(' · ')
  }
  const tracked=r=>s.marked.has(r.id)||s.reviews.has(r.id)
  function countTracked(){return new Set([...s.marked,...s.reviews.keys()]).size}
  function decisionPanel(r) {
    const v=s.reviews.get(r.id)||{}
    const opts=[v.flag?'unflag':'flag',v.action==='freeze'?'clear':'freeze',v.action==='reject'?'clear':'reject']
    return `<div class="review"><h3>Решение аналитика</h3>
      ${status(r)?`<strong>${status(r)}</strong>`:''}
      <div class="review-controls">${opts.map(k=>`<button class="btn minor" data-review="${k}" data-row="${r.index}">${decisions[k]}</button>`).join('')}</div>
      <small>Только для этой операции до смены файла или перезагрузки. Учебные действия не передаются в банк.</small></div>`
  }
  function confirmDecision(r,key) {
    openSheet(decisions[key]+' · '+E(r.id),`<div class="prose"><p>${E(r.a)} → ${E(r.b)} · ${E(r.amount)}</p>
      <p>${key==='flag'?'Метка «Мошенник» относится только к операции. Остальные переводы отправителя останутся без изменений.':'Новое решение заменит прежний статус операции. Метка «Мошенник» хранится отдельно.'}</p>
      <p>Действие попадёт в журнал сеанса. Балл не изменится. Реальные платежи не затрагиваются.</p>
      <div class="actions"><button class="btn minor" data-tx="${r.index}">Назад</button>
      <button class="btn primary" data-confirm="${key}" data-row="${r.index}">Подтвердить</button></div></div>`)
  }
  function applyDecision(r,key) {
    const v={flag:false,action:'',...s.reviews.get(r.id)}
    if(['flag','unflag'].includes(key)) v.flag=key==='flag'
    else v.action=key==='clear'?'':key
    const record={number:s.audit.length+1,utc:new Date().toISOString(),transaction:r.id,from:r.a,to:r.b,amount:r.amount,
      score:r.score,decision:decisions[key],...v,previous:s.audit.at(-1)?.hash||'0'.repeat(64)}
    s.audit.push({...record,hash:globalThis.traceHash(JSON.stringify(record))})
    if(v.flag||v.action) s.reviews.set(r.id,v)
    else s.reviews.delete(r.id)
    if(s.tab==='bookmark'&&s.page*pageSize>=filtered().length) s.page=Math.max(0,s.page-1)
    if(s.tab!=='routes') renderPage()
    else updateChrome()
    details(r)
    dialog.querySelector('.review button').focus()
  }
  function auditPanel() {
    if(!s.audit.length) return ''
    const valid=s.audit.every(({hash,...record},i)=>record.number===i+1&&record.previous===(s.audit[i-1]?.hash||'0'.repeat(64))&&globalThis.traceHash(JSON.stringify(record))===hash)
    return `<details class="history"><summary>Журнал решений (${s.audit.length}) · ${valid?'цепочка сверена':'нарушена целостность'}</summary>
      <p class="explain">Каждая запись включает SHA-256 предыдущей. Журнал локальный, без внешнего подтверждения. Сохраните его перед сменой файла.</p>
      ${button('Скачать JSON','audit','minor','download')}
      <ol>${s.audit.slice().reverse().map(v=>`<li><button class="text-link" data-tx="${ids.get(v.transaction).index}">${E(v.transaction)}</button> · ${v.decision} · ${new Date(v.utc).toLocaleString('ru-RU')}<small>${v.hash}</small></li>`).join('')}</ol></details>`
  }
  function saveAudit() {
    const log={journal:data.source,algorithm:'SHA-256',events:s.audit}
    if(desktop)return send({type:'audit',log})
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob([JSON.stringify(log,null,2)],{type:'application/json'}))
    a.download='review-log.json'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
  const groups=(data.communities||[]).map((g,i)=>{
    const legs=g.ids.map(id=>ids.get(id)).filter(Boolean).sort(byRisk)
    return {...g,i,legs,amount:moneyMinor(legs.reduce((v,r)=>v+BigInt(r.minor),0n)),high:legs.filter(r=>r.score>=70).length}
  })
  const groupButton=g=>`<button class="text-link" data-group="${g.i}">Группа ${g.i+1}</button>`
  function communityView(){
    const g=groups[s.group]
    if(!g) return `<section class="glass listing">
      <button data-do="accounts" class="text-link back">${icon('left',16)} Все счета</button>
      <h2>Сообщества · ${groups.length}</h2>
      <p class="explain">В каждой тройке все счета переводили деньги друг другу хотя бы в одном направлении. Тройки с общей парой объединены. Один счёт может входить в несколько групп. Анализ за весь журнал не меняет баллы.</p>
      ${!groups.length?empty('Троек с тремя связанными парами в журнале нет.'):`<div class="community-list">${groups.map(c=>`<button data-group="${c.i}"><b>Группа ${c.i+1}</b><span>Счетов ${c.members.length} · общих ${c.shared.length}</span><span>Переводов ${c.ids.length}</span><span>Высокий риск · ${c.high}</span><strong>${c.amount}</strong>${icon('right',15)}</button>`).join('')}</div>`}
      </section>`
    const member=v=>`<button class="text-link" data-ac="${accountMap.get(v).index}">${E(v)}</button>`
    return `<section class="glass listing"><button data-group="-1" class="text-link back">${icon('left',16)} Сообщества</button>
      <div class="list-head"><h2>Группа ${g.i+1} · ${g.members.length} ${plural(g.members.length,'счёт','счёта','счетов')}</h2><strong>${g.amount}</strong></div>
      <p class="explain">Пар в тройках ${g.pairs} · внутренних переводов ${g.ids.length} · с высоким риском ${g.high}</p>
      <div class="peers">${g.members.map(member).join('')}</div>
      ${g.shared.length?`<details class="history"><summary>Связи с другими группами · общих счетов ${g.shared.length}</summary>
      ${g.shared.map(v=>`<div class="peers">${member(v)} → ${groups.filter(c=>c!==g&&c.members.includes(v)).map(groupButton).join(' ')}</div>`).join('')}</details>`:''}
      ${transferList(g.legs)}</section>`
  }
  function operations(){
    const active=Boolean(s.onlyRaised||s.query||s.gap||s.risk>=0||s.order!=='risk'||inPeriod())
    return `<section class="glass listing">
      ${s.tab==='bookmark'?auditPanel():''}
      <div class="filters toolbar"><div class="query-box"><span>Поиск</span>${search(s.query,'ID, счёт или банк')}</div>
      ${selectField('risk','Уровень риска',tierOptions,s.risk,true)}
      ${selectField('gap','Интервал',[['','Любой'],[60,'До 1 минуты'],[300,'До 5 минут'],[900,'До 15 минут'],[3600,'До 1 часа']],s.gap,true)}
      ${selectField('order','Сортировка',[['risk','Выше риск'],['new','Сначала новые'],['old','Сначала ранние'],['money','Больше сумма']],s.order,true)}</div>
      ${data.experimental?`<label class="pilot-option"><input type="checkbox" data-field="onlyRaised" ${s.onlyRaised?'checked':''}>Только операции, которым сеть повысила балл</label>`:''}
      <div class="matches"><span aria-live="polite">Найдено ${fmt(filtered().length)}</span><button data-do="clear" class="text-link" ${active?'':'hidden'}>Сбросить</button></div>
      <div class="results">${transferList(filtered())}</div>
    </section>`
  }
  function details(r) {
    const route=routeIndex.get(r.id)
    const marked=s.marked.has(r.id)
    const values=[['Дата и время',dateLabel(r.day)+' '+timeOf(r)],['Банк отправителя',r.bankFrom],['Банк получателя',r.bankTo],['Канал',r.channel],['Город',r.city],['Возраст счёта отправителя',r.age==null?'':r.age+' дн.']].filter(([,v])=>v&&v!=='—')
    openSheet(E(r.id),`
      <div class="value-row"><strong>${E(r.amount)}</strong>${score(r,true)}</div>
      <div class="pair-links">
        <button data-ac="${accountMap.get(r.a).index}"><small>Отправитель</small>${E(r.a)}</button>${icon('arrow')}
        <button data-ac="${accountMap.get(r.b).index}"><small>Получатель</small>${E(r.b)}</button>
      </div>
      <dl>${values.map(([k,v])=>`<div><dt>${k}</dt><dd>${E(v)}</dd></div>`).join('')}</dl>
      ${data.experimental?`<div class="model-votes"><div>Основной режим <strong>${r.standard}/100</strong></div><div>Экспериментальная сеть <strong>${r.pilot}/100</strong></div><small>В итог идёт больший балл. Это приоритет проверки. Вероятность мошенничества неизвестна.</small></div>`:''}
      <h3>На момент перевода</h3>
      ${r.reasons.map((why,i)=>`<div class="why">${r.points[i]?`<b>+${r.points[i]}</b>`:''}<span>${E(why)}</span></div>`).join('')}
      ${r.usual&&!r.reasons.some(text=>text.includes("больше медианы"))?`<p class="usual">${E(r.usual)}</p>`:''}
      ${decisionPanel(r)}
      ${r.related.length?`<h3>Связанные переводы</h3>${r.related.map(link=>{
        const p=ids.get(link.id)
        if(!p)return ''
        return `<button class="related" data-tx="${p.index}">
          <span>${E(link.label)}<small>${E(p.id)} · ${timeOf(p)} · ${E(p.amount)}</small></span>
          <strong>${gapText(link.seconds)}</strong>${icon('right',15)}</button>`
      }).join('')}`:''}
      ${r.sources.length?`<details><summary>Поступления до вывода (${r.sources.length})</summary>${transferList(r.sources.map(id=>ids.get(id)),'mini')}</details>`:''}
      <div class="stack">
        ${route!==undefined?`<button class="btn primary" data-route="${route}">${icon('routes')} Открыть цепочку</button>`:''}
        <button class="btn ${route!==undefined?'minor':'primary'}" data-graph="${r.index}">Открыть на графе</button>
        <button class="btn plain" data-mark="${r.index}" aria-pressed="${marked}">${icon('bookmark',18)} ${marked?'Снять отметку':'Отметить для проверки'}</button>
      </div>`,'drawer')
  }
  function accountList(){
    const term=s.query.trim().toLowerCase()
    const list=accounts.filter(a=>matches(a.id,term)&&(s.risk<0||a.level===levels[s.risk]))
    if(!list.length) return empty('Счёт не найден. Измените ID или уровень риска.')
    return `<div class="rows accounts">
      <div class="grid-row names"><span>Счёт</span><span>Входящие</span><span>Получено</span><span>Исходящие</span><span>Отправлено</span><span>Риск</span><span></span></div>
      ${list.slice(s.page*pageSize,s.page*pageSize+pageSize).map(a=>`<button class="grid-row" data-ac="${a.index}">
        <b>${E(a.id)}</b><span>${a.incoming}</span><span>${E(a.received)}</span><span>${a.outgoing}</span><span>${E(a.sent)}</span>
        ${score(a)}${icon('right',16)}</button>`).join('')}</div>${pager(list.length)}`
  }
  function ledger(a){
    const inward=s.direction==='in',peer=inward?'a':'b'
    const list=rows.filter(r=>r[inward?'b':'a']===a.id)
    const peers=[...new Set(list.map(r=>r[peer]))]
    return `<section class="glass listing">
      <button data-do="accounts" class="text-link back">${icon('left',16)} Все счета</button>
      <div class="list-head"><div class="value-row"><h2>${E(a.id)}</h2>${score(a)}</div>
      <div class="actions"><button data-network="${a.index}" class="btn primary">${icon('routes',18)} Показать связи</button>
      <button ${data.publicDemo?"hidden":""} data-report="${a.index}" class="btn minor">${icon('download',18)} Отчёт по счёту</button></div></div>
      <p class="explain">${E(a.reasons.join(' '))}</p>
      <div class="peers">${groups.filter(g=>g.members.includes(a.id)).map(groupButton).join('')}</div>
      <div class="ledger-tabs">${[['in','Входящие',a.incoming,a.received],['out','Исходящие',a.outgoing,a.sent]].map(([dir,label,n,amount])=>
        `<button data-dir="${dir}" aria-pressed="${s.direction===dir}">${label} (${n})<b>${E(amount)}</b></button>`).join('')}</div>
      ${peers.length?`<details><summary>Контрагенты (${peers.length})</summary><div class="peers">${peers.map(v=>`<button class="text-link" data-ac="${accountMap.get(v).index}">${E(v)}</button>`).join('')}</div></details>`:''}
      ${list.length?transferList(list):empty(inward?'Входящих переводов нет.':'Исходящих переводов нет.')}
    </section>`
  }
  function accountsView(){
    if(s.group!==null)return communityView()
    if(s.account!=null) return ledger(accountRows[s.account])
    return `<section class="glass listing"><div class="filters">${search(s.query,'Поиск по счёту')}${selectField('risk','Риск счёта',tierOptions,s.risk)}<button class="btn minor" data-group="-1">${icon('routes',18)} Сообщества (${groups.length})</button></div>
      <div class="results">${accountList()}</div></section>`
  }
  function routeView(){
    if(!routes.length) return `<section class="glass listing">${empty('В этом журнале нет совпадений по сумме и времени. Связи можно посмотреть в карточке счёта.')}${button('Все счета','accounts','minor')}</section>`
    const route=routes[s.route]
    const next=routes.find(r=>r.kind===route.kind&&r.ids.length===route.ids.length&&r.ids.slice(0,-1).every((id,i)=>route.ids[i+1]===id))
    const first=route.legs[0],last=route.legs.at(-1)
    const retention=(Number(last.minor)/Number(first.minor)).toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:1})
    const path=[route.legs[0].a,...route.legs.map(r=>r.b)]
    return `<div class="route-choose">${selectField('route','Найденные маршруты',routes.map(r=>[r.i,r.kind+' · '+r.ids.join(' → ')]),s.route)}
      <div class="actions"><button data-route="${(s.route+routes.length-1)%routes.length}" class="circle" aria-label="Предыдущая цепочка">${icon('left')}</button><button data-route="${(s.route+1)%routes.length}" class="circle" aria-label="Следующая цепочка">${icon('right')}</button></div></div>
      <div class="path-summary"><b>${E(first.amount)} → ${E(last.amount)}</b><span>Прошло ${elapsedTime(first,last)}</span><span>Сохранено ${retention}</span><span>На узлах риск счёта</span></div>
      ${routeHTML}
      <section class="glass listing legs">
        <div class="legs-header"><h2>Переводы по порядку</h2><span>Риск операции</span></div>
        ${route.legs.map((r,i)=>`<button class="leg" data-tx="${r.index}">
          <span><b>${E(r.id)}</b><small>${dateLabel(r.day)} ${timeOf(r)}</small></span>
          ${pair(r)}<span><b>${E(r.amount)}</b><small>${interval(route.legs[i-1],r)}</small></span>
          ${score(r)}${icon('right',16)}</button>`).join('')}
        <div class="peers">${[...new Set(path)].map(id=>`<button class="btn minor" data-network="${accountMap.get(id).index}">Связи ${E(id)}</button>`).join('')}</div>
        ${next?`<button class="text-link" data-route="${next.i}">Продолжение с ${E(next.ids.at(-1))} ${icon('right',16)}</button>`:''}
        <p class="muted">Счёт оценён по всему журналу, операция — на момент перевода. Совпадение сумм и времени требует проверки.</p>
      </section>`
  }
  function runRoute(){
    const route=routes[s.route],legs=route.legs
    const path=[legs[0].a,...legs.map(r=>r.b)]
    const first=legs[0].day,last=legs.at(-1).day
    stopRoute=renderRoute(q('.content'),{
      title:route.kind,manual:s.manual,date:dateLabel(first)+(first===last?'':' – '+dateLabel(last)),
      steps:legs.map(r=>({...r,time:timeOf(r),tone:palette[levels.indexOf(r.level)]})),
      nodes:path.map(name=>{const a=accountMap.get(name);return {...a,name,tone:palette[levels.indexOf(a.level)]}})
    },value=>s.manual=value)
  }
  function rawData(){
    return `<section class="glass listing">
    <div class="list-head"><h2>Журнал переводов</h2>${data.publicDemo?'Конкурсный пример':button('Закрыть журнал','leave','minor')}</div>
    <p class="explain format">${E(data.format)}</p>
    <div class="filters">${search(s.query,'ID, счёт или банк')}</div>
    <div class="results">${transferList(filtered(),'raw')}</div>
    </section>`
  }
  function renderPage(top=false){
    stopRoute?.()
    stopRoute=null
    header()
    q('.content').innerHTML=({overview:summary,transfers:operations,routes:routeView,accounts:accountsView,bookmark:operations,data:rawData})[s.tab]()
    if(s.tab==='routes' && routes.length) runRoute()
    if(top) q('.shell').scrollIntoView({block:'start',behavior:'instant'})
  }
  function go(tab, settings={}) {
    closeSheet()
    Object.assign(s,filters,{tab,account:null,group:null},settings)
    renderPage(true)
  }
  function refreshList() {
    const results=q('.results')
    if(!results) return
    if(q('.matches')) {
      q('.matches span').textContent='Найдено '+fmt(filtered().length)
      q('[data-do=clear]').hidden=!(s.onlyRaised||s.query||s.gap||s.risk>=0||s.order!=='risk'||inPeriod())
    }
    results.innerHTML=s.tab==='accounts'?accountList():transferList(filtered(),s.tab==='data'?'raw':'full')
  }
  function demoGraph(account,hops){
    currentGraph={account,hops}
    const nodes=new Map([[account,[310,205]]])
    for(let i=1;i<=hops;i++){
      const ring=new Set()
      for(const {a,b} of rows){
        if(nodes.has(a)&&!nodes.has(b))ring.add(b)
        if(nodes.has(b)&&!nodes.has(a))ring.add(a)
      }
      let j=0
      for(const v of ring){
        const angle=j++*2*Math.PI/ring.size,k=i/hops
        nodes.set(v,[310+255*k*Math.cos(angle),205+175*k*Math.sin(angle)])
      }
    }
    const legs=rows.filter(r=>nodes.has(r.a)&&nodes.has(r.b))
    const count=new Map()
    const edges=legs.map(r=>{
      const [x,y]=nodes.get(r.a),[u,v]=nodes.get(r.b)
      const n=count.get(r.a)?.get(r.b)||0
      if(!count.has(r.a))count.set(r.a,new Map())
      count.get(r.a).set(r.b,n+1)
      const d=Math.hypot(u-x,v-y)||1,k=(10+n*20)/d
      const cx=(u+x)/2+(y-v)*k,cy=(v+y)/2+(u-x)*k
      return `<path d="M${x} ${y} Q${cx} ${cy} ${u} ${v}" fill="none" stroke="var(--muted)" marker-end="url(#tip)"><title>${E(r.id)} · ${E(r.a)} → ${E(r.b)} · ${E(r.amount)}</title></path>`
    })
    openSheet('Связи '+E(account),`<div class="map-bar"><span>Счетов ${nodes.size} · переводов ${legs.length}</span><div class="switch"><button data-depth="1" aria-pressed="${hops===1}">1 шаг</button><button data-depth="2" aria-pressed="${hops===2}">2 шага</button></div></div>
      <svg viewBox="0 0 620 410" width="100%"><defs><marker id="tip" refX="14" refY="4" markerWidth="16" markerHeight="8" orient="auto"><path fill="var(--muted)" d="M0 0L8 4L0 8Z"/></marker></defs>${edges.join('')}
      ${[...nodes].map(([id,[x,y]])=>{
        const a=accountMap.get(id)
        return `<circle cx="${x}" cy="${y}" r="5" fill="var(--${a.score>=70?'high':a.score>=40?'mid':'low'})"><title>${E(id)} · ${a.level} · ${a.score}</title></circle>${nodes.size<28||id===account?`<text x="${x}" y="${y+18}" text-anchor="middle" font-size="11" stroke="var(--sheet)" stroke-width="3" paint-order="stroke" fill="var(--ink)">${E(id)}</text>`:''}`
      }).join('')}</svg>
      <div class="peers">${[...nodes.keys()].map(id=>`<button class="text-link" data-ac="${accountMap.get(id).index}">${E(id)} · ${accountMap.get(id).level}</button>`).join('')}</div>
      ${transferList(legs,'mini')}`,'network-sheet')
  }
  function networkCmd(account,selected=null) {
    if(data.publicDemo)return demoGraph(account,1)
    closeSheet()
    currentGraph={type:'network',account,selected}
    send(currentGraph)
  }
  function chooseJournal(error=''){
    openSheet('Загрузить CSV',`<div class="prose">
      <p>Выберите синтетический журнал до 5 МБ. Обработка происходит только на этом Mac.</p>
      ${pilotChoice}
      ${error?`<p role="alert" class="error">${E(error)}</p>`:''}
      <div class="stack">${button('Выбрать CSV','nativeOpen','primary','upload')}
      ${button('Открыть конкурсный пример','nativeExample','minor')}</div>
      <details class="templates"><summary>Шаблоны CSV</summary>
      <p>Укажите дату со временем, отправителя, получателя и сумму в тенге. Если столбца ID нет, приложение создаст идентификаторы. Время с часовым поясом приводится к UTC+5.</p>
      ${Object.entries(data.templates).map(([id,name])=>`<div><button class="text-link" data-open-template="${id}">${E(name)}</button><button class="circle" aria-label="Сохранить ${id}.csv" title="Сохранить ${id}.csv" data-save-template="${id}">${icon('download',17)}</button></div>`).join('')}
      </details>
      <details><summary>Три тестовых журнала</summary><div class="stack">
        ${Object.entries(journals).map(([id,label])=>`<button class="btn minor" data-sample="${id}">${label}</button>`).join('')}
      </div></details>
      <details><summary>Конкурсный формат</summary><p>Сумма в тенге. Время записано как ГГГГ-ММ-ДД ЧЧ:ММ:СС.</p>
      <p>transaction_id, timestamp, sender_account, receiver_account, amount, channel, city, sender_account_age_days</p>
      ${button('Сохранить образец','template','minor','download')}</details>
      </div>`)
  }
  function matchColumns(schema) {
    const field=([key,label],i)=>`<label>${E(label)}
      <select name="${key}" ${i<4?'required':''}>
        <option value="">${i<4?'Выберите столбец':'Пропустить'}</option>
        ${schema.headers.map((name,n)=>`<option value="${n}" ${String(n)===schema.auto[key]?'selected':''}>${E(name)}</option>`).join('')}
      </select></label>`
    const entries=Object.entries(schema.labels)
    const hasExtra=entries.slice(6).some(([k])=>schema.auto[k])
    openSheet('Сопоставить столбцы',`<form class="mapping">
      <p role="alert" class="error">${E(schema.message)}</p>
      <p class="explain">${E(schema.filename)} · Выберите первые четыре поля. Если время в отдельном столбце, укажите его ниже.</p>
      <div class="mapping-grid">${entries.slice(0,6).map(field).join('')}</div>
      <details ${hasExtra?'open':''}><summary>Банки и другие поля</summary>
        <div class="mapping-grid">${entries.slice(6).map(entry=>field(entry,6)).join('')}</div>
      </details>
      <footer>${button('Другой CSV','upload','minor')}<button class="btn primary" type="submit">Открыть журнал</button></footer>
    </form>`)
  }
  let currentGraph=null
  function showNetwork(g){
    const account=accountMap.get(g.account)
    const legs=g.ids.map(id=>ids.get(id)).sort((a,b)=>a.stamp.localeCompare(b.stamp))
    openSheet('Связи '+E(g.account),`<div class="map-bar">
      ${score(account)}<span>Счетов ${g.count} · Переводов ${g.ids.length}</span>
      <div class="switch"><button data-depth="1" aria-pressed="${g.hops===1}">1 шаг</button><button data-depth="2" aria-pressed="${g.hops===2}">2 шага</button></div>
      </div><p class="explain">${E(account.reasons[0])}</p>
      <div class="plotly-map"><slot name="network"></slot></div>
      <div class="map-bar"><span>Низкий 0–39 · Средний 40–69 · Высокий 70–100</span>
      <button class="text-link" data-ac="${account.index}">Открыть счёт ${icon('right')}</button>
      <button ${data.publicDemo?"hidden":""} class="btn minor" data-report="${account.index}">Скачать отчёт по счёту</button></div>
      <details><summary>Все переводы (${legs.length})</summary>${transferList(legs,'mini')}</details>`,'network-sheet')
    // Plotly installs styles for its SVG layers in the document. Mount in
    // light DOM so these styles apply and dashboard .point rules cannot leak in.
    const map=document.createElement('div')
    graphMount=map
    map.slot='network'
    map.style.width='100%'
    map.setAttribute('aria-label','Направленные переводы для '+g.account)
    parentElement.host.append(map)
    const layout={...g.figure.layout,paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)'}
    if(root.classList.contains('night')){
      const color=c=>({'#C32843':'#ff94a1','#995200':'#f4c67e','#00765D':'#86cfb6','#5B799F':'#7991ae'})[c]||c
      for(const trace of g.figure.data) {
        if(trace.line) trace.line.color=color(trace.line.color)
        if(trace.marker?.color) {
          const c=trace.marker.color
          trace.marker.color=Array.isArray(c)?c.map(color):color(c)
          if(trace.marker.line) trace.marker.line.color=trace.name===g.account?'#e8edf5':'#10151d'
        }
        if(trace.textfont) trace.textfont.color='#10151d'
      }
      for(const a of layout.annotations||[]){
        a.bgcolor='rgba(16,21,29,.94)'
        a.font.color=color(a.font.color)
      }
    }
    if(window.Plotly) {
      window.Plotly.newPlot(map,g.figure.data,layout,{responsive:true,displaylogo:false,scrollZoom:true,displayModeBar:false})
        .catch(()=>{map.textContent='Не удалось отрисовать граф. Переводы доступны ниже.'})
    }else map.textContent='Не удалось загрузить библиотеку графа.'
  }
  on(root,'native',e=>{
    const {type,value}=e.detail
    if(type==='network') showNetwork(value)
    if(type==='error') chooseJournal(value)
    if(type==='columns') matchColumns(value)
    if(type==='saved'){
      const notice=document.createElement('div')
      notice.className='saved'
      notice.setAttribute('role','status')
      notice.textContent='Сохранено · '+value
      ;(dialog.open?dialog:root).append(notice)
      setTimeout(()=>notice.remove(),2600)
    }
  })
  function click(event){
    const el=event.target.closest('button,[data-filter]')
    if(!el||!root.contains(el)) return
    const d=el.dataset
    if(d.review)return confirmDecision(rows[d.row],d.review)
    if(d.confirm)return applyDecision(rows[d.row],d.confirm)
    if(d.group!==undefined)return go('accounts',{group:Number(d.group)})
    if(d.openTemplate) return send({type:'templateOpen',id:d.openTemplate})
    if(d.saveTemplate) return send({type:'templateSave',id:d.saveTemplate})
    if(d.sample) return send({type:'sample',id:d.sample})
    if(data.publicDemo&&d.depth)return demoGraph(currentGraph.account,Number(d.depth))
    if(d.depth) return send({...currentGraph,hops:Number(d.depth)})
    if(d.nav) return go(d.nav,d.nav==='overview'||d.nav==='bookmark'?{from:start,to:end}:{})
    if(d.filter!==undefined) return go('transfers',{risk:Number(d.filter)})
    if(d.bin!==undefined){
      const b=bins[Number(d.bin)]
      return go('transfers',{from:b.first,to:b.last})
    }
    if(d.tx!==undefined) {
      if(!dialog.open) {
        root.querySelectorAll('.selected-row').forEach(row=>row.classList.remove('selected-row'))
        el.classList.add('selected-row')
      }
      return details(rows[d.tx])
    }
    if(d.mark!==undefined){
      const row=rows[d.mark]
      s.marked.has(row.id)?s.marked.delete(row.id):s.marked.add(row.id)
      if(s.tab==='bookmark'&&s.page*pageSize>=filtered().length) s.page=Math.max(0,s.page-1)
      if(s.tab!=='routes') renderPage()
      else updateChrome()
      details(row)
      dialog.querySelector('[data-mark]').focus({preventScroll:true})
      return
    }
    if(d.ac!==undefined) {
      const a=accountRows[d.ac]
      return go('accounts',{account:Number(d.ac),direction:a.incoming?'in':'out'})
    }
    if(d.graph!==undefined) {
      const row=rows[d.graph]
      return networkCmd(row.a,row.id)
    }
    if(d.network!==undefined) return networkCmd(accountRows[d.network].id)
    if(d.report!==undefined) return setTriggerValue('request',{type:'report',account:accountRows[d.report].id})
    if(d.dir) {
      s.direction=d.dir;s.page=0
      renderPage()
      q('[data-dir="'+s.direction+'"]').focus({preventScroll:true})
      return
    }
    if(d.route!==undefined) return go('routes',{route:Number(d.route)})
    switch(d.do){
      case 'close': return closeSheet()
      case 'upload':if(desktop)return chooseJournal();closeSheet();return send({type:'upload'})
      case 'nativeOpen':return send({type:desktop?'open':'upload'})
      case 'audit':return saveAudit()
      case 'reset':return send({type:'reset'})
      case 'leave':return openSheet('Закрыть журнал?',`<p>Отметки и решения этого сеанса будут удалены. Исходный CSV останется на диске.</p><div class="stack">${s.audit.length?button('Скачать журнал решений','audit','minor'):''}${button('Закрыть журнал','reset','primary')}${button('Назад','close','minor')}</div>`)
      case 'nativeExport':return send({type:'export'})
      case 'nativeExample':return send({type:'example'})
      case 'template':return send({type:'exampleFile'})
      case 'theme':return toggleTheme()
      case 'help':return showHelp()
      case 'all':return go('transfers')
      case 'accounts':return go('accounts')
      case 'dates':return dates()
      case 'resetDates': return go(s.tab,{from:start,to:end})
      case 'clear':return go(s.tab,{from:start,to:end})
      case 'volume':
      case 'count': {
        const volume=d.do==='volume'
        if(volume===s.volume) return
        s.volume=volume
        q('.chart-head h2').textContent=volume?'Оборот':'Операции'
        q('.chart-head strong').textContent=volume?moneyMinor(bins.reduce((a,b)=>a+b.sum,0n)):fmt(bins.reduce((a,b)=>a+b.count,0))
        for(const b of root.querySelectorAll('.switch button')) b.setAttribute('aria-pressed',b===el?'true':'false')
        q('.chart').innerHTML=dailyChart(bins,volume)
        break
      }
      case 'prev':
      case 'next': {
        s.page+=d.do==='prev'?-1:1
        if(s.tab==='accounts'&&(s.account!==null||s.group!==null)) renderPage()
        else refreshList()
        const first=q('.listing .rows button')
        first?.focus({preventScroll:true})
        q('.listing').scrollIntoView({block:'start',behavior:'instant'})
        break
      }
    }
  }
  on(root,'click',click)
  on(root,'input',e=>{
    if(!e.target.hasAttribute('data-query')) return
    s.query=e.target.value;s.page=0;refreshList()
  })
  on(root,'change',e=>{
    const key=e.target.dataset.field
    if(!key) return
    s[key]=key==="onlyRaised"?e.target.checked:['risk','route'].includes(key)?Number(e.target.value):e.target.value
    s.page=0
    if(key==='route'){
      renderPage()
      q('[data-field="'+key+'"]').focus({preventScroll:true})
    }else refreshList()
  })
  on(dialog,'close',()=>{
    if(!dialog.open) clearNetwork()
    root.querySelectorAll('.selected-row').forEach(row=>row.classList.remove('selected-row'))
  })
  on(dialog,'submit',e=>{
    e.preventDefault()
    const form=new FormData(e.target)
    if(e.target.matches('.mapping')) return send({type:'mapColumns',fields:Object.fromEntries(form)})
    const from=form.get('from'),to=form.get('to')
    if(from>to) {q('[role=alert]').textContent='Дата начала позже даты окончания.';return}
    closeSheet()
    Object.assign(s,{from,to,page:0})
    renderPage()
  })
  on(dialog,'click',e=>{
    if(e.target!==dialog) return
    const r=dialog.getBoundingClientRect()
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom) closeSheet()
  })
  on(root,'keydown',e=>{
    if(!e.target.hasAttribute('data-bin')) return
    const i=Number(e.target.dataset.bin)
    const next={ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:bins.length-1}[e.key]
    if(next===undefined)return
    e.preventDefault()
    q('[data-bin="'+Math.min(bins.length-1,Math.max(0,next))+'"]').focus()
  })
  if(!blank)renderPage()
  const dispose=()=>{
    if(controller.signal.aborted) return
    clearNetwork()
    stopRoute?.()
    chrome?.dispose()
    controller.abort()
    if(dialog.open) dialog.close()
    URL.revokeObjectURL(exportURL)
    if(stateOwner.disposeTrace===dispose) delete stateOwner.disposeTrace
  }
  stateOwner.disposeTrace=dispose
  return dispose
}
