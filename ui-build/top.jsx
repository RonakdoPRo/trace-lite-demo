import {createRoot} from "react-dom/client"
import {useLayoutEffect, useRef} from "react"
import {TabBar,Button} from "glisse"
import styles from "./top.css"

// The real bitmap lets Glisse sample and refract the colour field in WebKit offline.
function Backdrop({dark}) {
  const canvas=useRef(null)
  useLayoutEffect(()=>{
    const el=canvas.current
    const draw=()=>{
      const w=el.width=Math.ceil(el.clientWidth*2),h=el.height=Math.ceil(el.clientHeight*2)
      if(!w||!h)return
      const c=el.getContext("2d")
      const g=c.createLinearGradient(0,0,w,h)
      const colors=dark?["#18293d","#204c63","#384687","#203658","#185363","#1b293d"]:
        ["#e5eefb","#b2e0ef","#bbc8f5","#d7e5fb","#a6ddf0","#dfebf8"]
      colors.forEach((color,i)=>g.addColorStop(i/(colors.length-1),color))
      c.fillStyle=g
      c.fillRect(0,0,w,h)
      // A continuous arc gives the moving glass lens a well-defined edge to bend.
      for(const [x,slant,opacity] of [[.28,.17,.23],[.68,-.15,.15],[.89,-.12,.1]]){
        c.beginPath()
        c.moveTo((x-slant)*w,0)
        c.bezierCurveTo(x*w,.35*h,x*w,.72*h,(x+slant)*w,h)
        c.lineTo((x+slant*.35)*w,h)
        c.quadraticCurveTo(x*w,h*.38,(x-slant)*w,0)
        c.fillStyle=dark?'rgba(127,207,255,'+opacity+')':'rgba(255,255,255,'+(opacity+.11)+')'
        c.fill()
      }
    }
    draw()
    const observer=new ResizeObserver(draw)
    observer.observe(el)
    return ()=>observer.disconnect()
  },[dark])
  return <canvas aria-hidden="true" ref={canvas} data-glisse-backdrop=""/>
}

import {sha256} from "@noble/hashes/sha2.js"
import {bytesToHex} from "@noble/hashes/utils.js"
globalThis.traceHash = text => bytesToHex(sha256(new TextEncoder().encode(text)))

function Bar({view,actions}) {
  const {dark,tab,marked,titles,paths,brand}=view
  const glyph=key=><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[key]}/></svg>
  const items=Object.entries(titles).map(([value,text])=>({
    value,label:<span className="trace-caption">{glyph(value)}{text}{value==="bookmark"&&marked>0?" "+marked:""}</span>
  }))
  const theme=dark?"Светлая тема":"Тёмная тема"
  const scroll=useRef(null)
  useLayoutEffect(()=>{
    const span=scroll.current
    // WebKit may omit the accessible name inside the lens's display:contents.
    span.querySelectorAll('[role=tab]').forEach((node,i)=>{
      const id=items[i].value
      node.setAttribute('aria-label',titles[id]+(id==="bookmark" && marked ? " "+marked : ""))
    })
    const i=items.findIndex(item=>item.value===tab)
    const w=span.firstElementChild.offsetWidth/items.length
    span.scrollLeft=Math.max(0,(i+.5)*w-span.clientWidth/2)
  },[tab,marked])
  return <div className="trace-chrome" data-theme={dark?"dark":"light"} lang="ru">
    <style>{styles}</style>
    <Backdrop dark={dark}/>
    <div className="trace-bar">
      <button type="button" className="trace-wordmark" aria-label="TRACE Lite, обзор" onClick={()=>actions.go("overview")} dangerouslySetInnerHTML={{__html:brand}}/>
      <div className="trace-tabs" ref={scroll}>
        <TabBar aria-label="Разделы" items={items} value={tab} onValueChange={actions.go}/>
      </div>
      <div className="trace-tools">
        {!view.publicDemo && <Button size="lg" icon={glyph("upload")} aria-label="Загрузить CSV" onClick={actions.upload}><span><span className="trace-verb">Загрузить </span>CSV</span></Button>}
        <Button size="lg" icon={glyph(dark?"sun":"moon")} title={theme} aria-label={theme} onClick={actions.theme}/>
        <Button size="lg" icon={glyph("help")} title="Как читать оценки" aria-label="Как читать оценки" onClick={actions.help}/>
      </div>
    </div>
  </div>
}

// Use the document for Glisse's stylesheet and backdrop, a named slot for the app.
globalThis.TraceGlass=(el,actions)=>{
  const root=createRoot(el)
  return {update(view){root.render(<Bar actions={actions} view={view}/>)},dispose(){root.unmount();el.remove()}}
}
