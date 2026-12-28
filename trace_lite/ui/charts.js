// The grid always encodes actual buckets. Never interpolate beyond the two
// neighbouring observations. Use integer hundredths for sums and tooltips.
const moneyMinor = minor => {
  const fraction = minor % 100n
  return fmt(minor / 100n) + (fraction ? ',' + String(fraction).padStart(2, '0').replace(/0$/, '') : '') + ' ₸'
}
const palette = ['high', 'mid', 'low']
const levels = ['Высокий', 'Средний', 'Низкий']
const limits = ['70–100', '40–69', '0–39']

function bucketize(rows,start,end) {
  const days = Math.round((Date.parse(end)-Date.parse(start))/86400000)+1
  const step = Math.max(1, Math.ceil(days / 40))
  const bins = Array.from({length:Math.ceil(days / step)},(_,i) => {
    const first = new Date(Date.parse(start)+86400000*i*step).toISOString().slice(0,10)
    const last = new Date(Date.parse(start)+86400000*Math.min((i+1)*step-1,days-1)).toISOString().slice(0,10)
    return {first, last, sum:0n, count:0}
  })
  for(const r of rows) {
    const bin=bins[Math.floor((Date.parse(r.day)-Date.parse(start))/(86400000*step))]
    bin.count++
    bin.sum+=BigInt(r.minor)
  }
  return bins
}
function dailyChart(bins,volume) {
  const w=600,h=164, range=Math.max(1,bins.length-1)
  const vals=bins.map(b => volume ? Number(b.sum)/100 : b.count)
  const max=Math.max(...vals,1)
  const exp=10**Math.floor(Math.log10(max))
  const top=volume?Math.ceil(max/exp*2)/2*exp:Math.ceil(max/2)*2
  const tick=val => {
    const [unit,suffix]=val>=1e12?[1e12,' трлн']:val>=1e9?[1e9,' млрд']:val>=1e6?[1e6,' млн']:val>=1000?[1000,' тыс.']:[1,'']
    return (val/unit).toLocaleString('ru-RU',{maximumFractionDigits:2})+suffix
  }
  const coords=vals.map((v,i)=>[bins.length===1?w/2:i*w/range,h-v*h/top])
  let path='M'+coords[0].join(' ')
  for(let j=1;j<coords.length;j++){
    const [px,py]=coords[j-1],[x,y]=coords[j]
    const handle=Math.min(12,(x-px)*.33)
    path+='C'+[px+handle,py,x-handle,y,x,y].join(' ')
  }
  const peak=vals.indexOf(Math.max(...vals))
  const grid=top<=3||(!volume&&top%2)?[0,1]:[0,.5,1]
  const labels=Array.from(new Set(Array.from({length:Math.min(6,bins.length)},(_,i)=>Math.round(i*range/Math.max(1,Math.min(5,bins.length-1))))))
  const positions=coords.map(([x,y],i)=>{
    const info=bins[i], amount=volume?moneyMinor(info.sum):fmt(info.count)
    const title=info.first===info.last ? dayLabel(info.first) : shortDate(info.first)+' – '+shortDate(info.last)
    const side=x/w>.74?'end':x/w<.26?'start':''
    return `<button type="button" class="point ${i===peak?'peak':''} ${side}" data-bin="${i}" aria-label="${title}, ${amount}" style="--left:${100*x/w}%;--level:${100*y/h}%;--band:${100/range}%">
      <i></i><span class="tip">${title}<b>${amount}</b></span></button>`
  }).join('')
  return `<div class="plot" role="group" aria-label="${volume?'Оборот':'Число переводов'} по датам">
    ${grid.map(d=>`<div class="gridline" style="bottom:${d*100}%"><span>${tick(d*top)}</span></div>`).join('')}
    <svg aria-hidden="true" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" class="series">
    <defs><linearGradient id="area" x1="0%" x2="0%" y1="0%" y2="100%">
    <stop offset="0" stop-color="var(--chart)" stop-opacity=".17"/>
    <stop offset="1" stop-color="var(--chart)" stop-opacity=".025"/></linearGradient></defs>
    <path d="${path}L${coords.at(-1)[0]} ${h}H${coords[0][0]}Z" fill="url(#area)"/>
    <path d="${path}" stroke="var(--chart)" stroke-width="2.25" stroke-linejoin="round" stroke-linecap="round" fill="none" vector-effect="non-scaling-stroke"/></svg>
    <div class="axis">${labels.map(i=>`<span style="left:${100*coords[i][0]/w}%">${dayLabel(bins[i].first)}</span>`).join('')}</div>
    ${positions}
  </div>`
}


function riskChart(rows) {
  const amounts=levels.map(label=>rows.filter(r=>r.level===label).length)
  const sizes=amounts.map(n=>rows.length?n/rows.length:0)
  const percentage=n=>n.toLocaleString('ru-RU',{style:'percent',maximumFractionDigits:1})
  return `<div class="stackbar" aria-hidden="true">${sizes.map((portion,i)=>
      `<span data-filter="${i}" class="${palette[i]}" style="width:${portion*100}%"></span>`).join('')}</div>
    <div class="key-list">${levels.map((lv,i)=>`
      <button data-filter="${i}" title="Показать операции с баллом ${limits[i]}">
        <span class="key-dot ${palette[i]}"></span><span>${lv}</span><small>${limits[i]}</small>
        <b>${fmt(amounts[i])}</b><span class="fraction">${percentage(sizes[i])}</span>${icon('right',15)}
      </button>`).join('')}
    </div>`
}
