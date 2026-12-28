const target = document.getElementById('studio').attachShadow({mode:'open'})
const statusText=document.getElementById('status')
const post=msg=>window.webkit.messageHandlers.trace.postMessage(JSON.stringify(msg))
let lastDraw
window.addEventListener('error',event=>{
  statusText.textContent='Ошибка интерфейса. '+event.message+' · '+event.lineno
})
window.receiveTrace=(type,value)=>{
  if(type==='loading'){
    statusText.textContent='Проверяем '+value+'…'
    return
  }
  statusText.textContent=''
  if(type==='data'){
    lastDraw?.()
    target.innerHTML='<style>'+styles+'</style><div class="workspace" lang="ru"></div>'
    lastDraw=render({parentElement:target,data:value,desktop:true,setTriggerValue:(_,cmd)=>post(cmd)})
    document.documentElement.style.colorScheme=target.querySelector('.night')?'dark':'light'
    window.scrollTo(0,0)
    return
  }
  target.querySelector('.workspace')?.dispatchEvent(new CustomEvent('native',{detail:{type,value}}))
}
post({type:'ready'})
