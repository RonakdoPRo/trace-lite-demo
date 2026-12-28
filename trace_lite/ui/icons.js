// Geometry only. All icons share a 24-unit stroke grid.
const paths = {
  sun:'M12 7a5 5 0 1 0 .01 0 M12 1v2m0 18v2M1 12h2m18 0h2M4 4l1.5 1.5m13 13L20 20M4 20l1.5-1.5m13-13L20 4',
  moon:'M21 14A9.3 9.3 0 0 1 10 3a9.4 9.4 0 1 0 11 11Z',
  overview:'M3 5.5A2.5 2.5 0 0 1 5.5 3H10v7H3ZM14 3h4.5A2.5 2.5 0 0 1 21 5.5V10h-7ZM3 14h7v7H5.5A2.5 2.5 0 0 1 3 18.5ZM14 14h7v4.5a2.5 2.5 0 0 1-2.5 2.5H14Z',
  transfers:'M3 7h17m-5-5 5 5-5 5M21 17H4m5 5-5-5 5-5',
  routes:'M8 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM22 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM15 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM7 9l3.5 6m3 0L17 9M8 6h8',
  accounts:'M3 20h18M5 17V10m5 7V10m4 7V10m5 7V10M2 7l10-5 10 5v1H2Z',
  bookmark:'M6 3.5a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1V21l-6-4-6 4Z',
  data:'M20 6a8 3 0 1 1-16 0 8 3 0 1 1 16 0ZM4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0',
  upload:'M12 16V3m-5 5 5-5 5 5M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  download:'M12 3v12m5-5-5 5-5-5M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  file:'M5 4a2 2 0 0 1 2-2h7l5 5v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2ZM13 2v6h6M9 13h6m-6 4h6',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9.2 9a2.8 2.8 0 1 1 4 2.5c-1.2.6-1.2 1-1.2 2.3M12 17h.01',
  arrow:'M5 12h14m-5-5 5 5-5 5',
  right:'m9 6 6 6-6 6',left:'m15 6-6 6 6 6', down:'m6 9 6 6 6-6',
  close:'M6 6l12 12M6 18 18 6',
  search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
  date:'M4 9h16M8 3v4m8-4v4M6 5h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM8 13h.2m3.8 0h.2m3.8 0h.2M8 17h.2m3.8 0h.2',
  bars:'M5 19v-6M12 19V5m7 14V9',
  line:'M3 17l6-7 4 4 8-10',menu:'M3 6h18M3 12h18M3 18h18',
  check:'M4 12l5 5L20 6',sort:'M8 20V4m-4 4 4-4 4 4M16 4v16m-4-4 4 4 4-4',
  play:'M7 4v16l13-8Z', pause:'M8 5v14m8-14v14',
  replay:'M4 11a8 8 0 1 1 2 7M4 5v6h6',
  filter:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm8 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  lock:'M7 10V7a5 5 0 0 1 10 0v3m-11 0h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Zm6 4v3',
}
function icon(id, size=20) {
  return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.75" fill="none" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`
}
const brand = `<svg aria-hidden="true" width="40" height="40" viewBox="0 0 44 44" fill="none">
  <path d="M6 30 19 10c1.5-2.5 4.6-2.5 6.1 0L38 30M9 32h26" stroke="currentColor" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>
  <g stroke="currentColor" stroke-width="4" fill="var(--logo)"><circle cx="22" cy="9.5" r="5.5"/><circle cx="7" cy="32" r="5.5"/><circle cx="37" cy="32" r="5.5"/></g></svg><span>TRACE <em>Lite</em></span>`
