import React,{useState,useRef,useEffect} from 'react'
import {AudioLines,Check,Download,FileText,Film,Play} from 'lucide-react'

const clock=seconds=>{
 const centis=Math.round(Number(seconds)*100)
 const two=n=>String(n).padStart(2,'0')
 return two(Math.floor(centis/6000))+':'+two(Math.floor(centis/100)%60)+'.'+two(centis%100)
}

// Report actual provider usage. Model names alone don't determine a bill.
export function RunDetails({job}){
 const calls=job.calls||[]
 const prior=job.originCalls||[]
 const remote=calls.filter(c=>!c.cached)
 const total=remote.reduce((sum,c)=>sum+(Number(c.tokens)||0),0)
 const fmt=n=>n.toLocaleString('zh-CN')
 if(!job.log?.length&&!calls.length)return null
 return <details className="run-detail">
  <summary>生成记录{calls.length>0&&<span> · {remote.length} 次模型请求 · {calls.length-remote.length} 次复用 · {total?fmt(total)+' tokens':remote.length?'用量未返回':'0 tokens'}</span>}</summary>
  {prior.length>0&&!calls.length&&<p>本次在本地复用 {prior.length} 次历史模型回复，未新增调用。原始任务用量为 {fmt(prior.reduce((sum,c)=>sum+(c.tokens||0),0))} tokens。</p>}
  {calls.length>0&&<>
   <ol>{calls.map((call,i)=><li key={i}>
    <div>{call.label||call.role}<small>{call.model}</small></div>
    <span>{call.cached?'已复用':call.tokens?fmt(call.tokens)+' tokens':'用量未返回'}</span>
   </li>)}</ol>
   <small>仅汇总模型服务返回的用量。费用以服务商账单为准。</small>
  </>}
  {job.log?.map((x,i)=><p key={i}><small>{new Date(x.at).toLocaleTimeString()}</small>　{x.text}</p>)}
 </details>
}

export function StudioReview({job,url,disabled,render,preview}){
 const ready=!!job.rendered
 const plan=ready&&job.finalPlan?.studio?job.finalPlan:job.plan
 const shots=plan.shots
 const player=useRef(null)
 const [now,setNow]=useState(0)
 const [broken,setBroken]=useState(false)
 const active=shots.findIndex((s,i)=>s.start<=now&&(now<s.end||i===shots.length-1))
 const [chosen,select]=useState(0)
 const focus=ready?Math.max(0,active):chosen
 const shot=shots[focus]
 const frame=plan.studio?.scenes?.[focus]
 const assets=(frame?.op==='scan'||frame?.op==='gallery')?frame.a.split('|').map(id=>job.repo.media.find(a=>a.name===id+'.img')).filter(Boolean):[]
 const source=frame?.op==='take'?(frame.kind==='program'?'终端输出回放':frame.kind==='video'?'候补实录':'实拍')+' · '+frame.times.length+' 帧':frame?.op==='signature'?'品牌收尾':assets.length?(assets[0].kind==='runtime'?'离线实拍 · 操作采样':assets[0].kind==='upload'?'用户素材':frame.op==='scan'&&assets[0].footage?'动态素材':'原图运镜'):frame?.op==='performance'?'功能示意 · '+frame.mode:({input:'输入示例 · 后接仓库画面',canvas:'程序插画 · 动作示意',kinetic:'动态排字',rewrite:'示例动画',strike:'按键示意',sculpt:'物件特写',seal:'品牌落版',trace:'路径动画'}[frame?.op]||shot.device)
 const events=(plan.events||[]).filter(e=>e.time>=shot.start&&e.time<shot.end)
 const music=job.request.music
 const duration=shots.at(-1).end
 const story=plan.studio?.story||job.brief?.angle||job.brief?.promise||plan.hook
 const jump=i=>{
  const start=shots[i].start
  if(!player.current){select(i);return}
  player.current.currentTime=start
  setNow(start)
  player.current.play().catch(()=>{})
 }
 const rows=useRef(null)
 useEffect(()=>{
  const area=rows.current,row=area?.children[focus]
  if(!area||!row||area.matches(':hover,:focus-within'))return
  if(row.offsetTop<area.scrollTop||row.offsetTop+row.offsetHeight>area.scrollTop+area.clientHeight){
   area.scrollTop=Math.max(0,row.offsetTop-area.clientHeight/3)
  }
 },[focus])
 return <section className="studio-review">
  <div className="watch">
   {ready?<video ref={player} controls playsInline preload="metadata" key={job.rendered}
    poster={job.poster?url+'poster.jpg?v='+job.rendered:undefined}
    onTimeUpdate={e=>setNow(e.currentTarget.currentTime)}
    onError={()=>setBroken(true)} src={url+'film.mp4?v='+encodeURIComponent(job.rendered)}/>
    :<div className="review-proof"><h3>渲染前核对</h3><p>检查画面中的功能、数据与产品说明。确认后可直接用当前分镜合成。</p>{preview}</div>}
   {broken&&<p role="alert">浏览器无法播放视频，可下载 MP4 在本机打开。</p>}
   <div className="film-strip" role="group" aria-label="镜头定位">
    {shots.map((s,i)=><button type="button" key={i} aria-label={'第 '+(i+1)+' 镜 '+clock(s.start)} aria-pressed={i===focus}
     title={clock(s.start)+' · '+s.headline} onClick={()=>jump(i)}
     style={{flexGrow:(s.end-s.start)/duration}}/>)}
   </div>
   <div className="row apart media-readout"><span><AudioLines size={16}/>{music?[plan.soundtrack,plan.bpm&&plan.bpm+' BPM',plan.studio?.arrangement].filter(Boolean).join(' · '):'静音'}</span>
    <time>{clock(ready?now:shot.start)} / {clock(duration)}</time></div>
   <div className="row apart export">
    {ready?<a className="primary compact" href={url+'film.mp4?download'}><Download size={17}/>下载 MP4</a>:
     <button type="button" className="primary compact" disabled={disabled} onClick={render}><Check size={18}/>确认并渲染</button>}
    <a href={url+'job.json?download'}><FileText size={16}/>导出方案</a>
   </div>
  </div>
  <div className="shot-list">
   <div className="row apart"><h3><Film size={17}/>分镜</h3><small>{shots.length} 镜{ready?' · 点击跳转播放':''}</small></div>
   <div className="shot-rows" ref={rows}>
    {shots.map((s,i)=><button type="button" key={i} onClick={()=>jump(i)} aria-current={i===focus?'true':undefined}>
     <time>{i===focus&&<Play size={10} fill="currentColor"/>}{clock(s.start)}</time>
     <strong>{s.headline||s.action||'镜头 '+(i+1)}</strong>
    </button>)}
   </div>
   <div className="shot-description">
    <small>第 {focus+1} 镜　{(shot.end-shot.start).toFixed(2)} 秒{music?'　'+events.length+' 个声音落点':''}</small>
    <p>{shot.action||shot.headline}</p>
    {source&&<small>{source}</small>}
    {assets.map(a=><div key={a.name}><small>{a.path}</small></div>)}
   </div>
  </div>
  {story&&<div className="story-line"><strong>影片主线</strong><span>{story}</span></div>}
 </section>
}
