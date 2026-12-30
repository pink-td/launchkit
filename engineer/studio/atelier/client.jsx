import React,{useEffect,useRef,useState} from 'react'
import{createRoot}from'react-dom/client'
async function request(path,data){const r=await fetch('/projects'+path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});const a=await r.json();if(!r.ok)throw Error(typeof a.detail==='string'?a.detail:'请核对输入');return a}
const labels={review:'待审片',running:'制作中',incomplete:'素材待补充',queued:'排队中',cancelled:'已暂停',stopping:'正在保存进度'}
function FeedbackPanel({id,version,player,refresh,tell}){
 const [items,update]=useState([]),[alternate,setAlternate]=useState(null),[busy,setBusy]=useState(false)
 const preview=useRef(null)
 const path='/'+id+'/feedback'
 const reload=async()=>{const data=await request(path);update(data.items);setAlternate(data.alternate)}
 useEffect(()=>{reload().catch(e=>tell(e.message))},[refresh])
 async function run(ticket,choice){
  setBusy(true)
  try{
   const endpoint=path+'/'+ticket.id
   if(choice)await request(endpoint+'/review',{choice,version,revision:ticket.payload.sha})
   else await request(endpoint+'/compare',{})
   await reload()
   tell(choice?'已记录复核意见，未改变发布状态。':'已生成对照稿，请回听同一时间点。')
  }catch(e){tell(e.message)}finally{setBusy(false)}
 }
 const labels={open:'待处理',compare:'待复核','prefer-original':'保留原配乐','prefer-alternate':'倾向对照稿',rework:'仍需修改'}
 function hear(v,at){
  if(!v)return
  document.querySelectorAll('audio').forEach(a=>a.pause())
  player.current.pause()
  preview.current.querySelectorAll('video').forEach(other=>other.pause())
  v.currentTime=Math.max(0,at-1)
  v.play().catch(()=>tell('播放失败，请重新核对审片版本。'))
 }
 return <div ref={preview}>{items.map(t=>{
  const active=t.version===version,ready=active&&t.payload
  return <section key={t.id} style={{display:'block',margin:'18px 0',overflowWrap:'anywhere'}}>
   <small>#{t.id} · {t.at.toFixed(2)} 秒 · {active?labels[t.status]:'历史反馈 · 版本已变更'}</small>
   <p>{t.reason}</p>
   {active&&<button onClick={()=>hear(player.current,t.at)}>回听原稿</button>}
   {active&&alternate&&t.status==='open'&&<button disabled={busy} onClick={()=>run(t)}>用配乐 {alternate} 生成对照稿</button>}
   {ready&&<><p>{t.payload.decision} · 仅供审片</p>
    <video preload="metadata" controls playsInline src={'/projects'+path+'/'+t.id+'/comparison'} onPlay={e=>{player.current.pause();preview.current.querySelectorAll('video').forEach(v=>{if(v!==e.currentTarget)v.pause()})}}/>
    <button onClick={e=>hear(e.currentTarget.previousElementSibling,t.at)}>回听对照稿</button>
    {t.status==='compare'&&['prefer-original','prefer-alternate','rework'].map(c=><button key={c} disabled={busy} onClick={()=>run(t,c)}>{labels[c]}</button>)}
   </>}
  </section>
 })}</div>
}
function App(){
 const [jobs,list]=useState([]),[id,pick]=useState(()=>sessionStorage.getItem('launchkit.selected')||''),[job,show]=useState(null),[url,input]=useState(''),[prompt,brief]=useState(''),[note,write]=useState(''),[msg,tell]=useState(''),[busy,wait]=useState(false),[raw,switchRaw]=useState(false)
 const player=useRef(null), draft=useRef(null)
 useEffect(()=>{write('');draft.current=null},[id,job?.cuts?.[0]?.version])
 const [refresh,reload]=useState(0)
 useEffect(()=>{let live=true;switchRaw(false);if(id)sessionStorage.setItem('launchkit.selected',id);async function poll(){try{let a=await request('');if(!live)return;list(a);if(!id&&a.length)pick(a[0].id);else if(id){try{const q=await request('/'+id);if(live)show(q)}catch(e){if(live&&a.length&&!a.some(p=>p.id===id))pick(a[0].id);else throw e}}}catch(e){tell(e.message)}}poll();const timer=setInterval(poll,4500);return()=>{live=false;clearInterval(timer)}},[id])
 const wrap=fn=>async e=>{e.preventDefault();wait(true);tell('');try{await fn()}catch(e){tell(e.message)}finally{wait(false)}}
 const pending=useRef(false)
 const submit=wrap(async()=>{
  if(pending.current)return
  pending.current=true
  try{
   const body={url:url.trim(),prompt}
   const bytes=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(JSON.stringify(body)))
   const key='launchkit.submit.'+Array.from(new Uint8Array(bytes)).join('.')
   const nonce=sessionStorage.getItem(key)||crypto.randomUUID()
   sessionStorage.setItem(key,nonce)
   const p=await request('',{...body,nonce})
   sessionStorage.removeItem(key)
   pick(p.id);show(p);input('');brief('')
  }finally{pending.current=false}
 })
 const send=wrap(async()=>{
  const version=job.cuts[0].version
  if(draft.current?.id!==id||draft.current.version!==version)throw Error("版本已更新，请重新定位反馈时间点。")
  await request('/'+id+'/feedback',{reason:note,version,at:draft.current.at});write('');draft.current=null;reload(n=>n+1);tell('已记录这个时间点的反馈')})
 const act=cmd=>wrap(async()=>show(await request('/'+id+'/'+cmd,{})))
 const cuts=job?.cuts||[];const recording=cuts.find(c=>c.file.endsWith("operation.mp4"));const viewed=raw&&recording?recording:cuts[0]
 return <main><nav><b>LaunchKit<span>  /  Studio</span></b><span>本地试映室</span></nav><header><h1>让人看懂你的产品。</h1></header>
 <form onSubmit={submit}><input required aria-label="公开 GitHub 仓库" type="url" placeholder="https://github.com/owner/repo" value={url} onChange={e=>input(e.target.value)}/><input aria-label="创意提示" placeholder="希望观众记住什么？（可选）" maxLength={1500} value={prompt} onChange={e=>brief(e.target.value)}/><button disabled={busy}>开始制作 ↗</button></form>
 {msg&&<em role="status">{msg}</em>}<section><aside><small>作品库</small>{jobs.map(p=><button key={p.id} title={p.repo} className={p.id===id?'active':''} onClick={()=>{pick(p.id);tell('')}}><i className={p.state}/>{p.repo.split('/').pop()}</button>)}</aside>
 <article>{job&&job.id===id?<><div className="row"><h2>{job.repo}</h2><strong>{job.billing?'等待恢复额度':cuts[0]?.stage||labels[job.state]}</strong></div>{job.gap&&<p role="status">{job.gap}</p>}
 {cuts.length?<><video key={viewed.version+viewed.file} ref={player} controls playsInline src={viewed.src+'?v='+encodeURIComponent(viewed.version)} onPlay={e=>{const el=e.currentTarget;document.querySelectorAll('video,audio').forEach(v=>{if(v!==el)v.pause()})}}/><div className="row"><small>{cuts[0].disclosure}</small>{recording&&<button onClick={()=>switchRaw(!raw)}>{raw?'播放成片':'查看连续录像'}</button>}<a href={viewed.src+'?download=true&v='+encodeURIComponent(viewed.version)} download>下载 ↓</a></div>{!raw&&viewed.stage!=='历史审片稿'&&<form onSubmit={send}><input required maxLength={1200} placeholder="对当前时间点的反馈" value={note} onFocus={()=>player.current.pause()} onChange={e=>{
  if(!note)draft.current={id,version:cuts[0].version,at:player.current.currentTime}
  write(e.target.value)
 }}/><button disabled={busy}>保存反馈</button></form>}{!raw&&viewed.stage!=='历史审片稿'&&<FeedbackPanel key={id+cuts[0].version} id={id} version={cuts[0].version} player={player} refresh={refresh} tell={tell}/>}<hr/><small>两版配乐试听</small><div className="row">{cuts.filter(c=>c.file.endsWith(".wav")).map(x=><audio controls key={x.src} src={x.src+'?v='+encodeURIComponent(x.version)}/>)}</div></>:<div className="well">{(job.state!=='review'||!job.gap)&&<p role="status">{job.message}</p>}{['queued','running'].includes(job.state)&&<button onClick={act('cancel')}>暂停</button>}{['cancelled','incomplete'].includes(job.state)&&<button onClick={act('resume')}>继续制作</button>}</div>}</>:<small>提交公开仓库后，制作记录会保存在这里。</small>}</article></section></main>
}
createRoot(document.getElementById('app')).render(<App/>)