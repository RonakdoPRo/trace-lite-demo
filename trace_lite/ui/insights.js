const journals={everyday:'Повседневные',mixed:'Смешанные',shift:'Нагрузка на магазины'}
function gapText(seconds) {
  if(seconds>3600)return Math.floor(seconds/3600)+" ч "+Math.floor(seconds/60)%60+" мин"
  return [Math.floor(seconds / 60), seconds % 60].map(n=>String(n).padStart(2,'0')).join(':')
}
function nearTime(row) {
  const first=row.related[0]
  if(!first||first.seconds>3600) return '<span class="muted">—</span>'
  const label=first.label+' · '+first.id
  return '<span class="time-gap" title="'+escapeHtml(label)+'">'+gapText(first.seconds)+'<small>'+escapeHtml(first.id)+'</small></span>'
}
