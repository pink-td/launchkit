(elements)=>{
 const cf=s=>String(s||'').replace(/\s+/g,' ').slice(0,62)
 const W=innerWidth,H=innerHeight
 let list=[]
 for(let i=0;i<elements.length;i++){
   let e=elements[i],r=e.getBoundingClientRect(),s=getComputedStyle(e)
   if(r.width<4||r.height<4||s.display==='none'||s.visibility==='hidden'||e.disabled||e.closest('[inert]'))continue
   let kind=e.tagName.toLowerCase(), type=e.type||e.getAttribute('role')||''
   const box=[r.left,r.top,r.width,r.height].map(Math.round)
   let target=e.getAttribute('href')||''
   if(kind==='a'&&/^(?:https?:|mailto:|\/\/)/i.test(target)&&!target.startsWith(location.origin+'/'))continue
   if(kind==='input'&&['hidden','file'].includes(type))continue
   if(e.id&&e.id.length<44)kind+='#'+e.id
   const label=cf(e.ariaLabel||e.getAttribute('aria-label')||e.title||e.placeholder||e.labels?.[0]?.textContent||e.querySelector('title')?.textContent||e.innerText||e.getAttribute('data-tooltip')||e.name||target||e.querySelector('svg')?.getAttribute('class')||e.getAttribute('class'))
   const value=(type==='password'||type==='email')?'':cf(e.value)
   const opts=cf(e.getAttribute('data-list')||Array.from(e.options||e.list?.options||[]).map(v=>v.value).join(','))
   let hit=document.elementFromPoint(r.left+r.width/2,r.top+Math.min(70,r.height/2))
   const visible=r.top<H&&r.bottom>0&&r.right>0&&r.left<W&&(!hit||e.contains(hit)||hit.contains(e))
   if(!visible&&r.top<H&&r.bottom>0)continue
   let info={i,kind,type,label,box,visible}
   if(e.dataset.lkHit)info.pointer=e.dataset.lkHit
   if(e.isContentEditable)info.edit=true
   if(e.closest('dialog,[role="dialog"],[role="alertdialog"],[aria-modal="true"]'))info.dialog=true
   if(opts)info.opts=opts
   if(value)info.value=value
   if(e.checked)info.checked=true
   if(e.min||e.max)info.range=[e.min,e.max,e.step]
   if(document.activeElement===e)info.active=true
   list.push(info)
 }
 const weight=e=>(e.visible?20:0)+(e.edit||/^(input|select|textarea)/.test(e.kind)?9:0)+(e.dialog?30:0)+(e.box[0]>W*.18?4:0)
 return list.sort((a,b)=>weight(b)-weight(a)).slice(0,74)
}