import {Builder} from './Builder.jsx'
import React,{useState as use,useEffect as effect,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {Github,ArrowRight,ArrowLeft,ArrowUp,ArrowDown,SlidersHorizontal,Settings2,Plus,Play,Layers,AudioLines,Film,Download,Clapperboard,Check,ChevronDown,X,TriangleAlert,FileText,Trash2,BookOpen,RefreshCw,Monitor,LoaderCircle,ExternalLink,FolderOpen,Save,SquareCheck,Clock3,Copy} from 'lucide-react'
import './style.css'
import {Report,Fact} from './Report.tsx'
import {StudioReview,RunDetails} from './StudioReview.jsx'
const token=document.querySelector('meta[name=session]').content
const states={reading:'读取仓库',thinking:'分析产品',directing:'设计分镜',polishing:'复核故事与证据',waiting:'等待渲染',rendering:'合成画面与声音',review:'待确认',failed:'任务中断',cancelled:'已取消',ready:'已完成'}
const busy=j=>j&&['reading','thinking','directing','polishing','waiting','rendering'].includes(j.state)
import library from './catalog.json'
const options=Object.fromEntries(Object.entries(library.scores).map(([k,v])=>[k,k+' · '+v]))
const tracks={auto:'导演选曲',...options,flare:'Flare · 电子律动 / 120',drive:'Drive · 铜管切分 / 132',velvet:'Velvet · 松弛碎拍 / 96',pulse:'Pulse · 四拍舞曲 / 120',prism:'Prism · 玻璃音色 / 144',orbit:'Orbit · 空间合成器 / 108',keys:'Keys · 摇摆电钢 / 84'}
function Track({value,onChange,auto=false}){
 const [listen,play]=use('');const clip=value==='auto'?listen:value
 return <div className="audition"><label>配乐与节拍<select value={value} onChange={e=>onChange(e.target.value)}>{Object.entries(tracks).filter(([k])=>(auto&&k==='auto')||k in options||k===value).map(([k,x])=><option key={k} value={k}>{x}</option>)}</select></label>
 {value==='auto'&&<details onToggle={e=>{if(!e.currentTarget.open)play('')}}><summary>试听配乐风格</summary><select aria-label="仅试听" value={listen} onChange={e=>play(e.target.value)}><option value="">选择试听曲目</option>{Object.entries(options).map(([k,x])=><option key={k} value={k}>{x}</option>)}</select></details>}
 {clip in options&&<audio key={clip} controls preload="none" src={'/listen/'+clip}/>}</div>
}
function Look({plan,set}){
 const key=plan.palette
 return <div className="audition"><div className="twocol"><label>美术方向<select value={key} onChange={e=>set({...plan,palette:e.target.value})}>{Object.entries(library.palettes).map(([k,x])=><option key={k} value={k}>{x}</option>)}</select></label>
 <label>开场方式<select value={plan.opening} onChange={e=>set({...plan,opening:e.target.value})}>{Object.entries({action:'先看操作',contrast:'前后对比',payoff:'先看成果',type:'动态标题'}).map(([k,x])=><option key={k} value={k}>{x}</option>)}</select></label></div>
 {key in library.palettes&&<img src={'/look/'+key} alt="当前主题的五个背景" width="100%"/>}</div>
}
function Rationale({j}){
 const c=j.creative
 if(!c?.selected?.angle||!Array.isArray(c.concepts))return null
 return <details className="choices"><summary>导演选案 · {String(c.selected.angle)}</summary>
 <p>{String(c.why||'')}</p><p>{String(c.art||'')}　{String(c.rhythm||'')}</p>
 <p>{library.palettes[j.plan?.palette||c.palette]}　/　{j.plan?.soundtrack||c.soundtrack}</p>
 {c.concepts.map((v,i)=><p key={i}>{i===c.choice?'采用':'候选'}　{String(v.angle)}　→　{String(v.payoff)}</p>)}</details>
}
const base={builder:true,container:true,local:false,vision:false,external:false,uploads:[],demoUrl:'',capture:true,refresh:true,track:'auto',repo:'',audience:'自动识别',seconds:30,focus:'',breadth:'auto',music:true,language:'中文',review:false,fps:60}
async function api(path,data){
 const r=await fetch('/api/'+path,data?{method:'POST',headers:{'Content-Type':'application/json','X-Session':token},body:JSON.stringify(data)}:{})
 const x=await r.json();if(!r.ok)throw Error(x.error);return x
}
function Seg({value,opts,on}){
 return <div className="seg">{opts.map(([k,v])=><button type="button" key={String(k)} aria-pressed={value===k} className={value===k?'picked':''} onClick={()=>on(k)}>{v}</button>)}</div>
}
function Switch({value,on,label}){return <button className={'switch '+(value?'checked':'')} type="button" aria-label={label} role="switch" aria-checked={value} onClick={()=>on(!value)}><i/></button>}
function App(){
 const [status,ss]=use({jobs:[],roles:[]}),[q,sq]=use(base),[error,err]=use(''),[settings,show]=use(false),[tab,st]=use(location.hash.slice(1)||'new'),[job,sj]=use(null),[submitting,setBusy]=use(false)
 const refresh=()=>api('status').then(ss).catch(()=>err('请检查本地服务是否仍在运行。'))
 const move=t=>{location.hash=t;st(t);err('');window.scrollTo(0,0)}
 const run=async fn=>{err('');setBusy(true);try{await fn();refresh()}catch(e){err(e.message)}finally{setBusy(false)}}
 effect(()=>{const f=()=>{st(location.hash.slice(1)||'new');err('')};window.addEventListener('hashchange',f);refresh();let i=setInterval(refresh,6000);return()=>{clearInterval(i);window.removeEventListener('hashchange',f)}},[])
 effect(()=>{
  if(tab==='new'||tab==='films'){sj(null);return}
  let alive=true,timer
  async function poll(){try{let j=await api('jobs/'+tab);if(!alive)return;sj(j);if(busy(j))timer=setTimeout(poll,1250);else refresh()}catch(e){if(alive)err(e.message)}}
  poll();return()=>{alive=false;clearTimeout(timer)}
 },[tab,submitting])
 const submit=()=>run(async()=>{const {files=[],...params}=q
 if(files.length>5)throw Error('每次最多上传 5 份素材')
 for(const f of files){
  if(f.size>40*1024*1024)throw Error('每份素材最多 40 MB')
  const r=await fetch('/api/media',{method:'POST',headers:{'Content-Type':f.type,'X-Session':token},body:f})
  const value=await r.json()
  if(!r.ok)throw Error(value.error)
  params.uploads=[...params.uploads,value.id]
 }
 const j=await api('create',params);sq(base);move(j.id)})
 const edit=()=>{sq({...base,...job.request,builder:true,container:true,local:false,vision:false,external:false,uploads:[]});move('new')}
 const act=(cmd,data={})=>run(async()=>{await api('jobs/'+job.id+'/'+cmd,data)})
 const keyCount=status.roles.filter(r=>r.ready).length
 return <>
 <header><div className="wrap bar">
 <button className="brand" onClick={()=>move('new')}><Logo/>LaunchKit</button>
 <nav><button className={tab==='new'?'here':''} onClick={()=>move('new')}>新建短片</button><button className={tab==='films'?'here':''} onClick={()=>move('films')}>作品库{status.jobs.length>0&&<small>{status.jobs.length}</small>}</button></nav>
 <button className="settings" onClick={()=>{refresh();show(true)}}><span className={'light '+(keyCount?'on':'')}/>{keyCount?keyCount+' / '+status.roles.length+' 已配置':'等待配置'} <Settings2 size={17}/></button></div></header>
 <main className="wrap">
 {error&&<div className="error"><TriangleAlert size={18}/>{error}<button onClick={()=>err('')}><X size={16}/></button></div>}
 {tab==='new'?<Create {...{q,sq,submit,submitting,status,move,show}}/>:tab==='films'?<><div className="row apart page"><h2>作品库</h2><button className="primary compact" onClick={()=>{sq(base);move('new')}}><Plus/>新建短片</button></div><History jobs={status.jobs} move={move}/></>:job?.id===tab?<Project key={tab} {...{job,act,edit,move,submitting}}/>:<div className="loading"><LoaderCircle className="spin"/>读取项目</div>}
 </main>
 {settings&&<Config status={status} refresh={refresh} close={()=>show(false)}/>}
 </>
}
function Logo(){return <svg viewBox="0 0 40 40" width="36" height="36" fill="none"><defs><linearGradient id="l" x2="1" y2="1"><stop stopColor="#8265ff"/><stop offset="1" stopColor="#344bf4"/></linearGradient></defs><rect x="0" y="0" width="40" height="40" rx="12" fill="url(#l)"/><path d="M12 9h6l-6 22H6.7zM21 9.8l13 10.4-18.65 10.6z" fill="white"/></svg>}
function Create({q,sq,submit,submitting,status,move,show}){
 const [open,setOpen]=use(false),[play,setPlay]=use(false)
 const field=(k,v)=>sq(o=>({...o,[k]:v}))
 const keyCount=status.roles.filter(s=>s.ready).length
 const featured=status.jobs.find(j=>j.rendered&&j.poster&&j.state==='ready')
 const prefix=featured?'/api/jobs/'+featured.id+'/':''
 
 return <>
 <div className="home">
 <section className="compose">
 <div className="eyebrow"><span/> GITHUB TO VIDEO</div>
 <h1>把开源项目<br/>变成<span>产品短片</span>。</h1>
 <form onSubmit={e=>{e.preventDefault();submit()}}>
 <label htmlFor="repo">GitHub 仓库</label>
 <div className="input"><Github size={21}/><input id="repo" required value={q.repo} placeholder="https://github.com/owner/repo" maxLength={330} onChange={e=>field('repo',e.target.value)}/>{q.repo&&<button type="button" onClick={()=>field('repo','')}><X size={16}/></button>}</div>
 <div className="try">支持公开仓库地址或 owner/repo</div>
 <div className="builder-intro"><b><Monitor size={16}/>Demo Builder</b> · 自动启动
 <small>从仓库构建演示页或拉取发行镜像，在隔离环境实测。没有录到有效操作时会暂停出片。</small></div>
 <div className="row apart length"><label>成片时长</label><Seg value={q.seconds} opts={[15,30,45,60].map(n=>[n,n+' 秒'])} on={v=>field('seconds',v)}/></div>
 <div className="row apart focuslabel"><label htmlFor="focus">想重点展示什么？</label><small>选填</small></div>
 <textarea id="focus" maxLength={500} rows={2} value={q.focus} placeholder="留空即可自动分析。也可以告诉导演目标观众和期望的效果。" onChange={e=>field('focus',e.target.value)}/>
 <button type="button" className="fold" onClick={()=>setOpen(!open)}><SlidersHorizontal size={16}/>创作设置 <small>{q.language} · {q.fps} fps · {q.music?'配乐开启':'静音'}</small><ChevronDown className={open?'flip':''} size={16}/></button>
 {open&&<div className="options">
 <label>目标观众<input value={q.audience} maxLength={90} onChange={e=>field('audience',e.target.value)}/></label>
 <div className="row apart"><label>功能取舍</label><Seg value={q.breadth} opts={[['auto','自动分配'],['deep','深入讲解'],['wide','多功能']]} on={v=>field('breadth',v)}/></div>
 <div className="row apart"><label>成片语言</label><Seg value={q.language} opts={[['中文','中文'],['English','English']]} on={v=>field('language',v)}/></div>
 <div className="row apart"><label>画面帧率</label><Seg value={q.fps} opts={[[30,'30 fps'],[60,'60 fps']]} on={v=>field('fps',v)}/></div>
 <div className="row apart"><label>配乐与音效</label><Switch label="配乐与音效" value={q.music} on={v=>field('music',v)}/></div>
 {q.music&&<Track auto value={q.track} onChange={v=>field('track',v)}/>}
 <div className="row apart"><label>跳过模型缓存</label><Switch label="跳过模型缓存" value={!!q.refresh} on={v=>field('refresh',v)}/></div>
 </div>}
 <details className="media-settings">
   <summary>补充演示素材 <small>{q.files?.length?q.files.length+' 个文件':'选填'}</small></summary>
   <p>有录屏时可作为候补。单张截图不能代替交互。请遮盖个人信息，素材识别文字会发送给配置的模型。</p>
   <input type="file" multiple accept="image/png,image/webp,image/jpeg,image/gif,video/mp4,video/webm,video/quicktime" onChange={e=>field('files',Array.from(e.target.files))}/>
   <small>图片、GIF、视频 · 最多 5 份，每份 40 MB，视频采样前 20 秒</small>
   <div className="row apart"><label>探索 README 外部媒体、文档与 Release</label><Switch label="外部素材" value={q.external} on={v=>field('external',v)}/></div>
   {status.vision?<div className="row apart"><label>发送素材及样帧到视觉模型</label><Switch label="视觉审片" value={q.vision} on={v=>field('vision',v)}/></div>:<small>未配置视觉接口，审片使用本地抽帧 OCR 与模型复述。</small>}
 </details>
 <div className="row apart review"><label>渲染前确认分镜</label><Switch label="渲染前确认分镜" value={q.review} on={v=>field('review',v)}/></div>
 <button disabled={submitting} className="primary">{submitting?'正在创建…':q.review?'实拍并生成分镜':'开始实拍与剪辑'}<ArrowRight size={20}/></button>
 <div className="hint">{keyCount<status.roles.length?'自动成片需要配置四个角色，动效设计师默认使用导演配置。':'将向已配置的模型发送需求、仓库片段和演示操作记录。'}<button type="button" onClick={()=>show(true)}>Agent 设置</button></div>
 </form></section>
 <aside>
 {featured&&<div className="showcase">
 <div className="row apart"><span className="tag"><Film size={16}/> {featured.parent?'原稿回放':'最近生成'}</span><small>1080p　{featured?.request.fps||60} fps</small></div>
 <div className="player">{play?<video controls autoPlay playsInline src={prefix+'film.mp4?v='+featured.rendered} onEnded={()=>setPlay(false)}/>:<button aria-label="播放成片" onClick={()=>setPlay(true)}><img src={prefix+'poster.jpg?v='+featured.rendered} alt={featured.request.repo}/><span className="play"><Play fill="currentColor" size={21}/></span><span className="duration">{featured?.request.seconds===60?'1:00':'0:'+(featured?.request.seconds||30)}</span></button>}</div>
 <div className="row apart"><div><h3>{featured.request.repo}</h3><button type="button" onClick={()=>move(featured.id)}>查看依据与分镜 <ArrowRight size={15}/></button></div><AudioLines className="wave" size={29}/></div>
 </div>}
 <div className="pipeline">{[['产品理解','筛选仓库证据，梳理卖点'],['自动实拍','运行应用，操作并取景'],['导演与剪辑','选镜、配乐并核验成片']].map(([x,y],i)=><div key={x}><b>0{i+1}</b><div><strong>{x}</strong><small>{y}</small></div></div>)}</div>
 </aside>
 </div>
 {status.jobs.length>0&&<section className="recent"><div className="row apart"><h3>最近项目</h3><button onClick={()=>move('films')}>全部作品 <ArrowRight size={16}/></button></div><History jobs={status.jobs.slice(0,3)} move={move}/></section>}
 </>
}
function History({jobs,move}){
 if(!jobs.length)return <div className="empty"><FolderOpen size={38}/><h3>还没有项目</h3>提交一个公开仓库后，分镜与成片会保存在这里。</div>
 return <div className="history">{jobs.map(j=><button key={j.id} onClick={()=>move(j.id)}><i><Clapperboard size={21}/></i><div><strong>{j.request.repo}{j.title?' · '+j.title:''}</strong><small>{j.updated||j.rendered||j.created?new Date(j.updated||j.rendered||j.created).toLocaleString('zh-CN'):states[j.state]} · {j.request.seconds} 秒{j.parent?' · 原稿回放':''}</small></div><span>{states[j.state]} {busy(j)&&j.percent+'%'}</span><ArrowRight size={17}/></button>)}</div>
}
function Config({close,status,refresh}){
 const [info,set]=use('')
 return <div className="overlay" onClick={close}><section className="dialog" role="dialog" aria-label="Agent 设置" onClick={e=>e.stopPropagation()}><div className="row apart"><h2>Agent 设置</h2><button onClick={close}><X/></button></div>
 <p>用文本编辑器打开本目录的 <b>.env</b>，为研究、策划、导演和动效设计填写 Chat Completions 兼容服务的地址、模型名与密钥。</p>
 {status.roles.map((r,i)=><article key={r.name}><strong>{r.name}</strong> · {r.ready?r.model:r.enabled?'配置未完成':'角色未配置'}<pre>{['PRODUCT','MARKETING','DIRECTOR','MOTION'][i]}_BASE_URL{String.fromCharCode(10)}{['PRODUCT','MARKETING','DIRECTOR','MOTION'][i]}_MODEL{String.fromCharCode(10)}{['PRODUCT','MARKETING','DIRECTOR','MOTION'][i]}_API_KEY</pre></article>)}
 <p>策划不填则沿用研究配置。共用密钥可填 DIRECTOR_API_KEY=@product。密钥只在后端读取。启用后，对应服务会收到公开仓库摘录及你的创作需求。动效设计师默认沿用导演接口。各阶段可复用相同输入的结果。配置状态不代表接口已验证。</p>
 <button className="primary" onClick={async()=>{await refresh();set('已重新读取配置')}}><RefreshCw size={17}/>{info||'刷新配置'}</button>
 </section></div>
}
function Project({job:j,act,move,edit,submitting}){
 const [editing,toggle]=use(false),[plan,set]=use(j.plan)
 const url='/api/jobs/'+j.id+'/',repo=j.repo,request=j.request,pending=busy(j)
 effect(()=>{if(!busy(j))set(j.plan)},[j.updated,j.state])
 const studio=!!j.plan?.studio&&j.plan.shots?.length>0
 const show=!studio&&!pending&&plan&&j.generation===4&&(editing||!j.rendered||j.state==='review')
 const patch=(i,obj)=>set({...plan,shots:plan.shots.map((s,k)=>k===i?{...s,...obj}:s)})
 const save=async cmd=>{if(cmd==='render'&&!window.confirm(j.rendered?'替换当前成片？请先核对示意内容及声明。':'已核对示意内容与证据，开始渲染？'))return;await act(cmd,plan);if(cmd==='render')toggle(false)}
 const notices=[...(j.plan?.issues||[]),...(j.quality?.concerns||[])]
 return <section className={studio?'project studio-project':'project'}>
 <div className="row apart"><button onClick={()=>move('films')}><ArrowLeft size={17}/> 作品库</button><button onClick={edit}>复用需求 <RefreshCw size={16}/></button></div>
 <h2>{request.repo}</h2>
 <p className="meta">{request.seconds} 秒 · 1080p · {request.fps} fps{j.parent&&" · 原稿回放"}{j.roles?.length>0&&<>　 /　{[...new Set(j.roles)].join("　→　")}</>}</p>
 {j.builder&&<Builder job={j} url={url} pending={pending}/>}
 {pending&&<div className="progress"><div className="row apart"><h3><LoaderCircle className="spin"/> {states[j.state]}</h3><strong>{j.percent}%</strong></div><div className="track"><i style={{width:j.percent+'%'}}/></div><div className="row apart"><small>{j.log?.at(-1)?.text}</small><button disabled={submitting} onClick={()=>act('cancel')}>取消</button></div></div>}
 {j.error&&<div className="error">{j.error}<button onClick={edit}>重新创建</button></div>}
 {notices.length>0&&<div className="warn">{notices.join('　')}</div>}
 {j.production&&!pending&&<details className="media-settings" open={j.state==='review'||j.state==='failed'}>
   <summary>取材与审片 <small>{j.production.usable.length} / {j.repo.media.length} 份演示素材</small></summary>
   <p>{String(j.production.request?.change||'')}</p>
   {j.production.errors.map((s,i)=><p key={i}>{s}</p>)}
   {j.screening&&<><strong>{j.screening.mode} · {j.screening.cut?'重剪':'初剪'}</strong><p>{String(j.screening.observed?.product||'')} {j.screening.notes}</p></>}
   {(j.plan?.issues||[]).map((s,i)=><p key={i}>{s}</p>)}
   <div className="sources">{j.repo.media.map(a=><div key={a.name}><b>{j.production.usable.includes(a.name)?'候选':'排除'} · {a.category}</b>　{a.path}　{a.shows}</div>)}</div>
   {j.production.uncovered.length>0&&<><strong>下列需求尚无直接画面</strong>{j.production.uncovered.map((s,i)=><small key={i}>{typeof s==='string'?s:JSON.stringify(s)}</small>)}<button type="button" onClick={edit}>补充录屏后重新创建</button></>}
 </details>}
 {studio&&!pending&&(j.pipeline!==9||j.rendered||j.state==="review"&&j.screening?.passed)&&<StudioReview job={j} url={url} disabled={submitting} render={()=>act('render')} preview={<Preview url={url} plan={{}} disabled={submitting}/>}/>}
 {!studio&&j.rendered&&!pending&&!editing&&<div className="output"><video poster={j.poster?url+'poster.jpg?v='+j.rendered:undefined} controls playsInline key={j.rendered} src={url+'film.mp4?v='+encodeURIComponent(j.rendered)}/><div className="row apart"><a className="primary compact" href={url+'film.mp4?download'}><Download size={18}/>下载 MP4</a>{j.generation===4&&<button onClick={()=>toggle(true)}>{j.plan?.motion?'查看时间线':'编辑分镜'}</button>}<a href={url+'job.json?download'}>导出方案 <FileText size={16}/></a></div></div>}
 <RunDetails job={j}/>
 <Rationale j={j}/>
 {repo&&j.brief&&<Report j={j} url={url}/>}

 {show&&plan.motion&&<section>
 <div className="row apart"><h3>动画时间线 · {plan.motion.nodes.length} 个对象组</h3><small>{plan.soundtrack} · {plan.bpm} BPM</small></div>
 <p>{plan.motion.sounds.length} 个音效落点 · {plan.motion.nodes.reduce((n,x)=>n+x.n,0)} 个实例</p>
 {plan.shots.map((s,i)=><article className="shot" key={i}><strong>{s.start.toFixed(2)} – {s.end.toFixed(2)} s</strong><p>{s.headline}</p></article>)}
 <div className="row apart actions"><Preview url={url} plan={plan} disabled={submitting}/><a href={url+'motion.json?download'}>下载动画数据</a><button className="primary compact" disabled={submitting} onClick={()=>save('render')}>导出 MP4</button></div>
 {editing&&<button onClick={()=>toggle(false)}>返回播放器</button>}</section>}
 {show&&!plan.motion&&<>
 <div className="row apart"><h3>分镜方案 · {plan.shots.length} 镜</h3><small>保存后重排时长</small></div>
 {plan.v===5&&<Look plan={plan} set={set}/>}
 {request.music&&<Track value={plan.soundtrack} onChange={v=>set({...plan,soundtrack:v})}/>}
 <label>开场<input value={plan.hook} maxLength={76} onChange={e=>set({...plan,hook:e.target.value})}/></label>
 {plan.shots.map((s,i)=><article className="shot" key={i}><div className="row apart"><strong>{s.start.toFixed(2)} – {s.end.toFixed(2)} s</strong><small>{s.visual==='capture'?'页面实拍':'示意动画'} · {s.features.join(' · ')}</small></div>
 {plan.v===5&&<div className="twocol"><label>场景<select value={s.set} onChange={e=>patch(i,{set:Number(e.target.value)})}>{library.sets[Object.keys(library.palettes).indexOf(plan.palette)]?.map((x,k)=><option key={k} value={k}>{x}</option>)}</select></label><label>运镜<select value={s.motion} onChange={e=>patch(i,{motion:e.target.value})}>{Object.entries({still:'固定',push:'推近',pull:'拉远',crane:'升降',track:'平移',arc:'环绕',rack:'变焦'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>}
 <label>标题<input value={s.headline} onChange={e=>patch(i,{headline:e.target.value})}/></label>
 {s.visual==='capture'?<img width="100%" src={url+s.asset}/>:s.items.map((x,k)=><label key={k}>画面 {k+1}<input value={x} maxLength={122} onChange={e=>patch(i,{items:s.items.map((y,a)=>a===k?e.target.value:y)})}/></label>)}
 <div className="twocol"><label>转场<select value={s.transition} onChange={e=>patch(i,{transition:e.target.value})}>{Object.entries({cut:'直切',match:'衔接',flare:'高光',whip:'横移',dissolve:'叠化',iris:'圆形揭示',wipe:'划像'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
 <label>声音<select value={s.cue} onChange={e=>patch(i,{cue:e.target.value})}>{Object.entries({tap:'轻触',lift:'上扬',drop:'下落',hit:'重拍'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
 <details><summary>引用证据</summary>{[s.source,...s.refs].map(id=><Fact id={id} key={id} repo={repo}/>)}</details></article>)}
 <label>片尾<input value={plan.closing} maxLength={76} onChange={e=>set({...plan,closing:e.target.value})}/></label>
 <div className="row apart actions"><Preview url={url} plan={plan} disabled={submitting}/><button onClick={()=>save('save')} disabled={submitting}>保存方案</button><button className="primary compact" disabled={submitting} onClick={()=>save('render')}>渲染成片</button></div>
 {editing&&<button onClick={()=>{toggle(false);set(j.plan)}}>返回播放器</button>}</>}
 </section>
}
function Preview({url,plan,disabled}){
 const [src,setSrc]=use(''),[loading,setLoad]=use(false),[problem,setProblem]=use('')
 effect(()=>()=>{if(src)URL.revokeObjectURL(src)},[src])
 async function preview(){
  setLoad(true);setProblem('')
  try{
    const r=await fetch(url+'preview',{method:'POST',headers:{'X-Session':token,'Content-Type':'application/json'},body:JSON.stringify(plan)})
    if(!r.ok)throw Error((await r.json()).error)
    setSrc(URL.createObjectURL(await r.blob()))
  }catch(e){setProblem(e.message)}finally{setLoad(false)}
 }
 return <><button type="button" onClick={preview} disabled={loading||disabled}>{loading?<LoaderCircle size={16} className="spin"/>:<Film size={16}/>} {loading?'抽帧中':'预览关键帧'}</button>
 {(src||problem)&&<div className="overlay frameOverlay" onClick={()=>{setSrc('');setProblem('')}}><div className="dialog frames" onClick={e=>e.stopPropagation()}><div className="row apart"><h3>分镜预览</h3><button onClick={()=>{setSrc('');setProblem('')}}><X/></button></div>{problem?<p>{problem}</p>:<><p>按时间顺序排列</p><img src={src} alt="关键帧"/></>}</div></div>}</>
}
createRoot(document.getElementById('root')).render(<App/>)