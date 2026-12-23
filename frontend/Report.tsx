import React from 'react'
type Evidence={id:string,kind:string,file:string,line:number,text:string}
type Repo={ref:string,repo:string,facts:Evidence[],media:any[],coverage:any}
export function Fact({repo,id}:{repo:Repo,id:string}){
 const f=repo.facts?.find(x=>x.id===id)
 if(!f)return null
 const link='https://github.com/'+repo.repo+'/blob/'+repo.ref+'/'+f.file.split('/').map(encodeURIComponent).join('/')+'#L'+f.line
 return <div className="fact"><a href={link} rel="noreferrer" target="_blank">{id}　{f.file} · L{f.line}</a><p>{f.text}</p></div>
}
export function Report({j,url}:{j:any,url:string}){
 const b=j.brief, r:Repo=j.repo,study=b.study
 if(!study)return <details><summary>旧版产品说明</summary><p>{b.position}</p>{b.features?.map((f:any,i:number)=><p key={i}>{f.title}　{f.value}</p>)}</details>
 return <div className="report">
 <section><div className="eyebrow">PRODUCT BRIEF　/　{r.ref?.slice(0,9)}</div>
 <h3>{b.promise}</h3><p>{study.identity}</p>
 <div className="split"><div><small>目标观众</small><p>{b.audience}</p><small>痛点</small><p>{b.problem}</p></div><div><small>主线</small><p>{b.angle}</p><small>取舍原因</small><p>{b.why}</p></div></div>
 <div className="row apart"><small>{r.coverage?.indexed} 个索引文件 · {r.coverage?.files?.length} 个引用文件 · {r.facts?.length||0} 条证据</small>
 <a href={url+'brief.json?download'}>下载简报与依据</a></div></section>
 <details><summary>用户实际路径与技术证据</summary>{[study.journey,study.technical].map((group:any[],n:number)=><div key={n}><h4>{n?'内部执行':'用户路径'}</h4>{group?.map((x:any,i:number)=><details key={i}><summary>{i+1}　{x.step}</summary>{x.refs?.map((id:string)=><Fact key={id} repo={r} id={id}/>)}</details>)}</div>)}
 {j.audit?.outputs?.length>0&&<details><summary>补查的交付位置与事件</summary>{j.audit.outputs.map((id:string)=><Fact key={id} repo={r} id={id}/>)}</details>}</details>
 <details><summary>候选主题与功能取舍</summary>{b.alternatives?.map((s:string,i:number)=><p key={i}>{s}</p>)}
 {Object.keys(b.capabilities||{}).map(k=>{const f=b.capabilities[k];return <details key={k}><summary>{b.hero?.includes(k)?'主线':b.support?.includes(k)?'备选':'省略'}　{f.title}　<small>{j.audit?.levels?.[k]}</small></summary><p>{f.value}</p><p>{b.omit?.[k]}</p>{f.refs?.map((id:string)=><Fact key={id} repo={r} id={id}/>)}</details>})}</details>
 <details><summary>采集素材与事实边界 · {r.media?.length||0} 份</summary>
 <div className="split">{r.media?.map(a=><a target="_blank" rel="noreferrer" href={a.url} key={a.name}><img alt={a.caption||a.path} loading="lazy" width="100%" src={url+a.name}/>{a.path}</a>)}</div>
 <p>{r.media?.length?"以上为采集到的候选素材。":"本次没有采集到产品截图。"}合成动画用于说明产品行为，不代表真实操作录屏。</p>
 {[...(b.limits||[]),...(study.questions||[]),...(j.plan?.notes||[])].map((s:string,i:number)=><p key={i}>{s}</p>)}</details>
 {j.quality?.scenes&&<details><summary>成片复查 · {j.quality.frameSamples} 帧抽样</summary><p>{j.quality.audio==='silent'?'静音':!j.quality.audioAnalysis?'无音频统计':('RMS '+j.quality.audioAnalysis.rmsDB+' dBFS · 峰值 '+j.quality.audioAnalysis.peakDB+' dBFS · '+j.quality.audioAnalysis.events+' 个动作音效位置')}</p><p>检查编码、连续空白、画面运动和音频电平。产品事实与审美仍需核对。</p><a href={url+'quality.json?download'}>检查数据</a></details>}
 </div>
}
