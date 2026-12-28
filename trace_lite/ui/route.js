const routeHTML = `<section class="player" aria-label="Воспроизведение переводов">
  <div class="heading"><h2></h2><span class="date"></span></div>
  <div class="now"><strong></strong><span class="current"></span></div>
  <div class="stage"><svg role="img" aria-label="Маршрут переводов"></svg></div>
  <div class="controls">
    <button type="button" class="play">
      <svg aria-hidden="true" viewBox="0 0 20 20"><path/></svg><span></span>
    </button>
    <div class="timeline" role="group" aria-label="Перейти к переводу"></div>
  </div>
  <div class="footer">
    <span class="step"></span>
    <label><input type="checkbox">Без анимации</label>
  </div>
</section>
`
// Streamlit v2 provides only JSON data to this renderer. CSV values are text nodes.
function renderRoute(parentElement, data, preferenceChanged) {
  const {steps, nodes} = data
  const root = parentElement.querySelector('.player')
  const find = selector => root.querySelector(selector)
  const svg = find('.stage svg')
  const play = find('.play')
  const check = find('input')
  const timeline = find('.timeline')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const short = (value, limit) => value.length > limit ? value.slice(0, limit - 1) + '…' : value
  const listen = new AbortController()
  const on = (el, event, fn) => el.addEventListener(event, fn, {signal:listen.signal})
  const segment = 1550
  const end = segment * steps.length
  let elapsed = 0, frame = 0, last = 0, running = false, visible = false
  let current = -1, edges = [], rings = [], marker, lastSize = ''

  find('h2').textContent = data.title
  find('.date').textContent = data.date
  check.checked = reduced.matches || data.manual
  svg.setAttribute('aria-label', nodes.map(n => n.name + ', ' + n.score + ', ' + n.level).join(' → '))
  timeline.replaceChildren()
  const buttons = steps.map((s, i) => {
    const b = document.createElement('button')
    b.type = 'button'
    b.setAttribute('aria-label', 'Шаг ' + (i+1) + ', ' + s.time + ', ' + s.id + ', ' + s.amount)
    const track = document.createElement('span')
    track.className = 'track'
    track.append(document.createElement('i'))
    b.append(track, s.time)
    on(b, 'click', () => select(i))
    on(b, 'keydown', event => {
      const index = {ArrowLeft:i-1, ArrowRight:i+1, Home:0, End:steps.length-1}[event.key]
      if (index === undefined) return
      event.preventDefault()
      const next = Math.max(0, Math.min(index, steps.length - 1))
      select(next)
      buttons[next].focus()
    })
    timeline.append(b)
    return b
  })

  function shape(tag, attrs, cls, text) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag)
    for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value)
    el.setAttribute('class', cls)
    if (text !== undefined) el.textContent = text
    svg.append(el)
    return el
  }
  function label(x,y,text,cls,anchor='middle',limit=15) {
    const el = shape('text',{x,y,'text-anchor':anchor},cls,short(text,limit))
    if (text.length > limit) {
      const title = document.createElementNS(svg.namespaceURI, 'title')
      title.textContent = text
      el.append(title)
    }
  }
  function draw() {
    const w = svg.clientWidth, h = svg.clientHeight
    if (w < 40 || h < 40 || lastSize === w + 'x' + h) return
    lastSize = w + 'x' + h
    const vertical = w < 480
    const radius = vertical ? 18 : w > 700 ? 23 : 20
    const inset = w > 700 ? 64 : 43
    const stride = (w - 2 * inset) / steps.length
    const coords = nodes.map((_,i) => vertical
      ? [27, 30 + i * (h - 60) / steps.length]
      : [inset + i * stride, (.40 + (i%2 ? -.15 : .15)) * h])
    svg.replaceChildren()
    if (!vertical) {
      for (const [x,y] of coords) shape('line',{x1:x,x2:x,y1:8,y2:y-radius-8},'tick')
    }
    edges = steps.map((s,i) => {
      const [x,y] = coords[i], [xx,yy] = coords[i+1]
      const d = vertical ? 'M '+x+' '+y+' L '+xx+' '+yy :
        'M '+x+' '+y+' C '+(x+stride*.46)+' '+y+' '+(xx-stride*.46)+' '+yy+' '+xx+' '+yy
      const line = shape('path',{d},'edge '+s.tone)
      const length = line.getTotalLength()
      const trail = shape('path',{d,'stroke-dasharray':length},'trail')
      const at = line.getPointAtLength(length * .5)
      const after = line.getPointAtLength(length * .5 + 1)
      const angle = Math.atan2(after.y-at.y, after.x-at.x) * 180 / Math.PI
      const transform='translate('+at.x+' '+at.y+') rotate('+angle+')'
      shape('path',{d:'M -6 -6 L 7 0 L -6 6 Z', transform},'path-arrow '+s.tone)
      if (vertical) {
        label(61,at.y+5,s.amount,'number','start',Math.floor((w-64)/9))
      } else if (w > 680) {
        label(at.x,at.y-26,s.amount,'number','middle',Math.floor(stride/15))
      }
      return {line, length, trail}
    })
    marker = shape('circle',{r:7},'cursor')
    rings = nodes.map((node,i) => {
      const [cx,cy] = coords[i]
      const ring = shape('circle',{cx,cy,r:radius+6},'ring '+node.tone)
      shape('circle',{cx,cy,r:radius},'circle '+node.tone)
      label(cx,cy+5,String(node.score),'node-score')
      if (vertical) {
        label(61,cy+5,node.name,'node-name','start',Math.max(6,Math.floor((w-160)/9)))
        label(w-4,cy+5,node.level,'level '+node.tone,'end')
      } else {
        label(cx,cy+radius+23,node.name,'node-name','middle',Math.floor(inset/4))
        label(cx,cy+radius+41,node.level,'level '+node.tone)
      }
      return ring
    })
    paint()
  }
  function paint() {
    const active = Math.max(0,Math.ceil(elapsed/segment)-1)
    if (active !== current) {
      current = active
      const s = steps[active]
      find('.now strong').textContent = s.amount
      find('.current').textContent = s.id
      find('.current').title = s.id
      find('.step').textContent = 'Шаг '+(active+1)+' из '+steps.length
      parentElement.querySelectorAll('.leg').forEach((el,index)=>el.classList.toggle('present',index===active))
      buttons.forEach((b,i) => b.setAttribute('aria-pressed',String(i === active)))
    }
    for (let i=0; i<steps.length; i++) {
      const fraction = Math.min(1,Math.max(0,elapsed/segment-i))
      const travel = Math.min(1,Math.max(0,(fraction-.1)/.75))
      const t = travel*travel*(3-2*travel)
      const edge = edges[i]
      buttons[i].querySelector('i').style.transform='scaleX('+fraction+')'
      if (!edge) continue
      const moving = i===active && t>0 && t<1 && !check.checked
      edge.trail.setAttribute('stroke-dashoffset', edge.length*(moving ? 1-t : 1))
      if (i === active) {
        marker.style.visibility = moving ? 'visible':'hidden'
        const point = edge.line.getPointAtLength(edge.length*t)
        marker.setAttribute('cx',point.x)
        marker.setAttribute('cy',point.y)
      }
    }
    rings.forEach((r,i) => r.style.opacity = i===active || i===active+1 ? 1 : 0)
  }
  function updateControl() {
    const manual = check.checked
    root.classList.toggle('still',manual)
    const again = elapsed>=end
    const name = manual ? (again?'К началу':'Далее') : running ? 'Пауза' : again ? 'Повторить' : elapsed ? 'Продолжить' : 'Запустить'
    find('.play span').textContent=name
    find('.play path').setAttribute('d', !manual && running ? 'M4 3h4v14H4zM12 3h4v14h-4z'
      : again ? 'M5 6H1V0l2.8 2.8A9 9 0 1 1 1 11h3a6 6 0 1 0 2-5.5L7 6z'
      : 'M4 2L18 10L4 18Z')
  }
  function tick(now) {
    frame = 0
    if (!running || !visible || document.hidden) return
    if (last) elapsed = Math.min(end,elapsed + Math.max(0,now-last))
    last = now
    paint()
    if (elapsed>=end) running=false
    if (running) frame=requestAnimationFrame(tick)
    else updateControl()
  }
  function schedule() {
    cancelAnimationFrame(frame)
    last=0
    if (running && visible && !document.hidden) frame=requestAnimationFrame(tick)
    updateControl()
  }
  function select(index) {
    running=false
    elapsed=(index+1)*segment
    paint()
    schedule()
  }
  function preference() {
    check.checked=reduced.matches || data.manual
    check.disabled=reduced.matches
    if (check.checked) select(Math.max(0,current))
    else schedule()
  }
  on(play,'click',() => {
    if (check.checked) return select((current+1)%steps.length)
    if (elapsed>=end) elapsed=0
    running=!running
    paint()
    schedule()
  })
  on(check,'change',() => {data.manual=check.checked; preferenceChanged(check.checked); select(current)})
  on(reduced,'change',preference)
  on(document,'visibilitychange',schedule)
  const resize = new ResizeObserver(draw)
  resize.observe(svg)
  const observer = new IntersectionObserver(entries => {
    visible=entries[0].isIntersecting
    schedule()
  })
  observer.observe(root)
  running=!check.checked
  draw()
  paint()
  preference()
  return () => {
    running=false
    cancelAnimationFrame(frame)
    resize.disconnect()
    observer.disconnect()
    listen.abort()
  }
}
