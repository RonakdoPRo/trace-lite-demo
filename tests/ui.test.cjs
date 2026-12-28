// Optional interaction tests. The application itself needs only Python.
const { test, before, after } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')
const { JSDOM } = require('jsdom')
const rootDir = path.resolve(__dirname, '..')
const script = ['icons', 'charts', 'route', 'insights', 'workspace']
  .map(part => fs.readFileSync(path.join(rootDir,'trace_lite','ui',part+'.js'),'utf8')).join('\n')
const data = JSON.parse(execFileSync(process.env.PYTHON || 'python', ['-c', `
import json
from trace_lite.data import DEMO
from trace_lite.analysis import analyze
from trace_lite.ui import display_data
print(json.dumps(dict(display_data(analyze(DEMO.read_bytes()), True),
                      revision=1, source="transactions.csv", demo=True)))
`], {cwd:rootDir,maxBuffer:4*1024*1024}))
let render, dom
before(async () => {
  dom = new JSDOM('<body></body>', {pretendToBeVisual:true})
  const win = dom.window
  global.document = win.document
  global.AbortController = win.AbortController
  global.FormData = win.FormData
  global.cancelAnimationFrame = win.cancelAnimationFrame.bind(win)
  global.matchMedia = () => Object.assign(new win.EventTarget(), {matches:true})
  global.ResizeObserver = global.IntersectionObserver = class {observe(){} disconnect(){}}
  win.HTMLElement.prototype.scrollIntoView = () => {}
  win.HTMLDialogElement.prototype.showModal = function(){this.open = true}
  win.HTMLDialogElement.prototype.close = function(){this.open = false}
  render = (await import('data:text/javascript;base64,' + Buffer.from(script).toString('base64'))).default
})
after(()=>dom.window.close())

function mount(t, payload=data) {
  const host = document.createElement('section')
  document.body.append(host)
  const parentElement = host.attachShadow({mode:'open'})
  parentElement.innerHTML = '<div class="workspace"></div>'
  const q = s => parentElement.querySelector(s)
  const all = s => [...parentElement.querySelectorAll(s)]
  const events = []
  const draw = () => render({parentElement,data:payload,setTriggerValue:(key,value)=>events.push({key,value})})
  const click = s => {assert.ok(q(s),s); q(s).click()}
  const input = (s, v, event='input') => {
    q(s).value = v
    q(s).dispatchEvent(new dom.window.Event(event,{bubbles:true}))
  }
  let dispose = draw()
  t.after(() => {dispose(); host.remove()})
  return {q,all,click,input,events,redraw(){dispose=draw()}}
}

test('risk queue, drill-down by day, totals, unfiltered export', async t=>{
  const {q,all,click} = mount(t)
  assert.equal(q('.chart-head strong').textContent,'52 570 190 ₸')
  assert.deepEqual(all('.key-list b').map(b=>Number(b.textContent)),[59,59,882])
  assert.equal(q('.tid').textContent,'T000437')
  click('[data-do=count]')
  assert.equal(q('.chart-head strong').textContent, '1 000')
  click('[data-bin="14"]')
  assert.equal(q('h1').textContent,'Операции')
  assert.ok(all('.grid-row time').every(el=>el.textContent.startsWith('15.11')))
  assert.equal(await (await fetch(q('a[download]').href)).text(),data.csv)
  click('[data-nav=overview]')
  click('.key-list [data-filter="0"]')
  assert.match(q('.pager').textContent,/из 59/)
  click('[data-do=next]')
  assert.match(q('.pager').textContent,/16–30/)
  assert.ok(all('.rows .score').every(el=>el.textContent.includes('Высокий')))
})

test('search, evidence, mark, rerender, filter, one click per command', t=>{
  const {q,all,click,input,events,redraw} = mount(t)
  click('[data-nav=transfers]')
  input('[data-query]','t000319')
  assert.equal(all('button.grid-row').length,1)
  click('button.grid-row')
  assert.equal(all('.sheet .mini button').length,11)
  click('[data-mark]')
  click('[data-do=close]')
  redraw()
  assert.equal(q('[data-query]').value,'t000319')
  click('[data-nav=bookmark]')
  assert.equal(q('.tid').textContent,'T000319')
  input('[data-field=risk]', '2', 'change')
  assert.ok(q('.empty'))
  click('[data-do=clear]')
  click('button.grid-row')
  click('[data-graph]')
  assert.deepEqual(events,[{key:'request',value:{type:'network',account:'ACC0126',selected:'T000319'}}])
  click('[data-nav=data]')
  assert.match(q('.format').textContent,/Конкурсный CSV/)
})

test('reduced motion, chronological amounts and continuation', t=>{
  const {q,all,click} = mount(t)
  click('button.grid-row')
  assert.deepEqual(all('.why>b').map(b=>b.textContent),['+88','+10'])
  click('[data-route]')
  assert.ok(q('.player input').checked)
  assert.equal(q('.play span').textContent,'Далее')
  assert.equal(q('.now strong').textContent,'752 000 ₸')
  click('.play')
  assert.equal(q('.current').textContent,'T000435')
  assert.match(q('.leg.present').textContent,/25 мин 12 с/)
  click('.timeline button:last-child')
  assert.equal(q('.now strong').textContent,'691 800 ₸')
  assert.match(q('.leg.present').textContent,/36 мин 36 с/)
  click('.legs [data-route]')
  assert.match(all('.leg').at(-1).textContent,/T000438/)
})

test('account directions and report', t=>{
  const {q,click,events} = mount(t)
  click('button.grid-row')
  click('.pair-links button')
  assert.equal(q('.listing h2').textContent,'ACC0108')
  click('[data-dir=in]')
  assert.equal(q('.pair span:last-child').textContent,'ACC0108')
  click('[data-dir=out]')
  assert.equal(q('.pair span:first-child').textContent,'ACC0108')
  click('[data-report]')
  assert.equal(events[0].value.account,'ACC0108')
  assert.equal(events[0].value.type,'report')
  click('[data-network]')
  assert.equal(events[1].value.account,'ACC0108')
  assert.equal(events[1].value.type,'network')
})

test('journal text is inert, including on a single-date chart',t=>{
  const id='<img src=x onerror=alert(1)>'
  const payload={...data,source:id,tx:[{...data.tx[0],id,city:id}],routes:[],models:[]}
  const {q,all,click} = mount(t,payload)
  assert.equal(all('.point').length,1)
  assert.equal(q('.tid').textContent,id)
  click('button.grid-row')
  assert.equal(q('.sheet h2').textContent,id)
  assert.ok(!q('img'))
})

test('risk shares, keyboard chart navigation, theme and return from a drawer', t=>{
  const {q,all,click,input} = mount(t)
  assert.deepEqual(all('.fraction').map(el=>el.textContent.replace(/\s/g,'')),['5,9%','5,9%','88,2%'])
  const path = () => q('.series path[stroke]').getAttribute('d')
  const first = path()
  assert.ok(first.includes('C'))
  const day = q('[data-bin="0"]')
  day.focus()
  day.dispatchEvent(new dom.window.KeyboardEvent('keydown',{bubbles:true,key:'ArrowRight'}))
  assert.equal(day.getRootNode().activeElement.dataset.bin,'1')
  click('.theme')
  click('.key-list [data-filter="0"]')
  input('[data-field=order]','money','change')
  const values = all('button.grid-row').map(el=>Number(data.tx[Number(el.dataset.tx)].minor))
  assert.equal(values.length,15)
  assert.deepEqual([...values].sort((a,b)=>b-a),values)
  click('[data-do=next]')
  const id=q('.tid').textContent
  click('button.grid-row')
  assert.equal(q('.drawer h2').textContent,id)
  assert.match(q('.drawer .score').textContent,/\/ 100Высокий/)
  click('[data-do=close]')
  assert.equal(q('.tid').textContent,id)
  assert.equal(q('[data-field=order]').value,'money')
  assert.match(q('.pager').textContent,/16–30 из 59/)
  click('[data-nav=overview]')
  assert.equal(path(),first)
  assert.equal(q('.series path[stroke]').getAttribute('stroke'),'var(--chart)')
})

test('top navigation, previous payment time, drill down and clear', t=>{
  const {q,all,click,input}=mount(t)
  assert.equal(all('.topline nav [data-nav]').length,6)
  assert.equal(q('aside,[data-nav=triggers]'),null)
  click('[data-nav=transfers]')
  assert.equal(q('[data-field=signal]'),null)
  input('[data-field=gap]','300','change')
  input('[data-query]','T000610')
  assert.equal(all('.tid').length,1)
  assert.match(q('.time-gap').textContent,/01:20T000609/)
  click('button.grid-row')
  click('button.related')
  assert.equal(q('.drawer h2').textContent,'T000609')
  click('[data-do=close]')
  click('[data-do=clear]')
  assert.equal(q('[data-do=clear]').hidden,true)
  click('button.grid-row')
  click('[data-route]')
  assert.match(q('.path-summary').textContent,/752 000 ₸ → 691 800 ₸/)
  assert.match(q('.path-summary').textContent,/Сохранено 92\s*%/)
})

test('native Plotly uses the document stylesheet and releases old layers', t=>{
  const {q,click} = mount(t)
  const root=q('.workspace')
  const plots=[], removed=[]
  global.window=dom.window
  window.Plotly={
    newPlot:async el=>{plots.push(el)},
    purge:el=>removed.push(el)
  }
  t.after(()=>{delete dom.window.Plotly;delete global.window})
  click('.theme')
  const show=hops=>root.dispatchEvent(new dom.window.CustomEvent('native',{detail:{
    type:'network',
    value:{account:'ACC0127',count:3,ids:['T000433','T000435'],hops,
      figure:{data:[{mode:'markers',marker:{color:['#C32843','#995200']}}],layout:{}}}
  }}))
  show(1)
  assert.equal(plots.length,1)
  assert.equal(plots[0].getRootNode(),document)
  assert.equal(plots[0].assignedSlot,q('.plotly-map slot'))
  show(2)
  assert.equal(removed[0],plots[0])
  assert.ok(!plots[0].isConnected)
  assert.equal(q('[data-depth="2"]').getAttribute('aria-pressed'),'true')
  assert.equal(q('.network-sheet .mini .tid').textContent,'T000433')
  click('[data-do=close]')
  q('dialog').dispatchEvent(new dom.window.Event('close'))
  assert.deepEqual(removed,plots)
  assert.equal(document.querySelector('[slot=network]'),null)
})

test('map an unrecognized header without losing the active journal',t=>{
  const {q,all,click,events}=mount(t)
  const schema={filename:'file.csv',message:'Проверьте названия',headers:['item','dest','<img>','cost'],
    auto:{sender_account:'0',receiver_account:'1',amount:'3'},labels:{sender_account:'Откуда',receiver_account:'Куда',timestamp:'Время',amount:'Сумма'}}
  q('.workspace').dispatchEvent(new dom.window.CustomEvent('native',{detail:{type:'columns',value:schema}}))
  assert.ok(!q('img'))
  assert.equal(all('form.mapping select').length,4)
  q('[name=timestamp]').value='2'
  click('.mapping button[type=submit]')
  assert.deepEqual(events[0].value,{type:'mapColumns',fields:{sender_account:'0',receiver_account:'1',timestamp:'2',amount:'3'}})
  assert.equal(q('h1').textContent,'Обзор')
})

test('start empty, load on demand only', t=>{
  const {q,click,events}=mount(t,{tx:[],routes:[],csv:'',accounts:[],revision:0})
  assert.equal(q('.grid-row'),null)
  assert.equal(events.length,0)
  click('[data-do=theme]')
  click('[data-do=nativeOpen]')
  assert.equal(events.at(-1).value.type,'upload')
  click('[data-do=nativeExample]')
  assert.equal(events.at(-1).value.type,'example')
})

test('review is reversible and cannot change the exported score', async t=>{
  global.traceHash=text=>require('node:crypto').createHash('sha256').update(text).digest('hex')
  const {q,click,redraw}=mount(t)
  click('[data-tx]')
  assert.ok(q('.usual'))
  click('[data-review=flag]')
  click('dialog [data-tx]')
  assert.equal(q('.review strong'),null)
  for(const key of ['flag','freeze','reject']){
    click('[data-review='+key+']')
    click('[data-confirm='+key+']')
  }
  assert.equal(q('.review strong').textContent,'Мошенник · Отклонена')
  click('[data-do=close]')
  redraw()
  click('[data-nav=bookmark]')
  assert.match(q('.history').textContent,/3.*цепочка сверена/)
  assert.match(q('.rows .tid').textContent,/Отклонена/)
  click('.rows [data-tx]')
  for(const key of ['clear','unflag']){
    click('[data-review='+key+']')
    click('[data-confirm='+key+']')
  }
  click('[data-do=close]')
  assert.equal(q('.rows .tid'),null)
  assert.match(q('.history').textContent,/5.*цепочка сверена/)
  assert.equal(await (await fetch(q('a[download]').href)).text(),data.csv)
})

test('demo groups, paged internal transfers, neighborhoods and no uploads', t=>{
  const {q,click}=mount(t,{...data,publicDemo:true})
  assert.equal(q('[data-do=upload]'),null)
  click('[data-nav=accounts]')
  click('[data-group]')
  click('.community-list button')
  assert.match(q('.list-head').textContent,/Группа 1/)
  click('[data-do=next]')
  assert.match(q('.pager').textContent,/16–30/)
  click('.rows [data-tx]')
  click('[data-graph]')
  click('[data-depth="2"]')
  assert.ok(q('dialog svg marker'))
})

test('pilot opt-in, comparison, filtered queue and distinct download',t=>{
  const start=mount(t,{tx:[],routes:[],csv:'',accounts:[],revision:0})
  assert.equal(start.q('[data-pilot]').checked,false)
  start.click('[data-pilot]')
  start.click('[data-do=nativeOpen]')
  assert.equal(start.events.at(-1).value.experimental,true)
  const tx=data.tx.map(r=>({...r,standard:r.score,pilot:0}))
  const row=tx.find(r=>r.score===0)
  Object.assign(row,{pilot:87,score:87,level:'Высокий'})
  const {q,click,all}=mount(t,{...data,tx,experimental:true})
  assert.equal(q('a[download]').download,'pilot-results.csv')
  click('[data-nav=transfers]')
  click('[data-field=onlyRaised]')
  assert.equal(all('.rows [data-tx]').length,1)
  click('.rows [data-tx]')
  assert.match(q('.model-votes').textContent,/87\/100/)
})
