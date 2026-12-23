() => {
 const w=document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
 const visible=[]
 for(let i=0;i<3500 && visible.length<190 && w.nextNode();i++){
   const node=w.currentNode,e=node.parentElement,s=node.data.trim()
   if(!s || !e || e.closest('script,style,template,[hidden],[inert],[aria-hidden=true],textarea,option')) continue
   if(e.checkVisibility && !e.checkVisibility({opacityProperty:true,visibilityProperty:true}))continue
   let hidden=false
   for(let a=e; a && a!==document.body; a=a.parentElement){
     const style=getComputedStyle(a)
     if(style.clipPath==='inset(50%)'||style.clip!=='auto'||Number(style.opacity)<.08||
        (a.offsetWidth<=2&&a.offsetHeight<=2&&style.overflow==='hidden')||parseFloat(style.fontSize)<3){hidden=true;break}
   }
   if(hidden)continue
   const r=document.createRange()
   r.selectNodeContents(node)
   const b=r.getBoundingClientRect()
   if(b.width<2||b.height<5||b.right<0||b.bottom<0||b.left>innerWidth||b.top>innerHeight)continue
   const x=Math.max(0,b.left)+(Math.min(innerWidth,b.right)-Math.max(0,b.left))*.43
   const y=Math.max(0,b.top)+(Math.min(innerHeight,b.bottom)-Math.max(0,b.top))*.5
   const top=document.elementFromPoint(x,y)
   if(!top||(!e.contains(top)&&!(top.contains(e)&&e.parentElement===top)))continue
   if(e.closest('[contenteditable=true],[contenteditable=plaintext-only]'))visible.push('⌨ '+s.slice(0,160))
   else visible.push(s.slice(0,160))
 }
 return visible
}