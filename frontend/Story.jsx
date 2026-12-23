import React from 'react'
import {ExternalLink} from 'lucide-react'
const modes={state:['状态变化','观察对象','初始正常状态','异常状态'],delivery:['消息送达','接收渠道','具体对象','收到的结果'],interact:['操作反馈','具体输入','执行动作','可见结果'],screen:['页面推进','输入内容'],dialogue:['问答演示','问题','回答'],match:['检索匹配','目标条目'],branch:['条件分流','判断条件','第一种结果','第二种结果'],merge:['双路汇聚','输入一','输入二','合并结果'],transform:['前后对比','变化前','变化后'],rank:['候选排序','原候选项','上升到首位的项','第三项'],stream:['逐段输出','第一段','第二段','第三段'],focus:['关键词切换','主词','补充词'],code:['源文件聚焦']}
function Fact({repo,id}){
 const f=repo.facts.find(f=>f.id===id)
 if(!f)return null
 const link='https://github.com/'+repo.repo+(f.line?'/blob/'+repo.ref+'/'+f.file.split('/').map(encodeURIComponent).join('/')+'#L'+f.line:'')
 return <div className="fact"><a href={link} target="_blank" rel="noreferrer">{id}　{f.file}{f.line?' · '+f.line:''} <ExternalLink size={13}/></a><p>{f.text}</p></div>
}
export function Story({repo:r,brief:b,plan}){
 const info=r.coverage
 return <section className="research">
 {info&&<div className="metrics">{[[info.files.length,'取证文件'],[info.implementation,'实现与测试'],[info.examples,'结构化示例'],[r.media.length,'可用画面']].map(([n,t])=><div key={t}><b>{n}</b><small>{t}</small></div>)}</div>}
 {b.problem&&<><h4>用户遇到的具体问题</h4><p>{b.problem}</p><h4>这条片要证明的价值</h4><p>{b.promise}</p><h4>贯穿全片的对象</h4><p>{b.object}</p></>}
 {b.route&&<div className="routes"><h4>动作与证据</h4>{b.route.map((s,i)=><details key={i}><summary>{String(i+1).padStart(2,'0')}　{s.step}</summary>{s.refs.map(id=><Fact key={id} id={id} repo={r}/>)}</details>)}</div>}
 {b.conflicts?.length>0&&<div className="warn"><strong>文档与实现差异</strong>{b.conflicts.map((s,i)=><p key={i}>{s}</p>)}</div>}
 <details><summary>功能取舍 · {b.features.length} 项</summary>{b.features.map((x,i)=><p key={i}><strong>{plan?.shots.some(s=>[s.source,...(s.refs||[])].includes(x.source))?'已引用':'未引用'} / {x.title}</strong>　{x.why||x.value}</p>)}</details>
 {plan?.notes?.length>0&&<div><h4>导演复核</h4>{plan.notes.map((n,i)=><p key={i}>{n}</p>)}</div>}
 </section>
}
export function ShotFields({s,repo:r,patch,url}){
 const fields=modes[s.visual]?.slice(1)||[]
 const names=[...fields]
 while(names.length<s.items.length&&s.visual!=='code'&&s.visual!=='screen')names.push('画面元素 '+(names.length+1))
 const update=(i,v)=>{let a=s.items.slice();a[i]=v;patch({items:a})}
 return <>
 <label>标题<input value={s.headline} maxLength={58} onChange={e=>patch({headline:e.target.value})}/></label>
 {s.intent&&<small>{s.intent}</small>}
 <div className="twocol"><label>表现方式<select value={s.visual} onChange={e=>{
 const visual=e.target.value,fields=modes[visual].slice(1)
 patch({visual,asset:visual==='screen'?r.media[0].name:'',items:fields.map((f,i)=>s.items[i]||[s.headline,s.caption||s.headline,s.headline][i])})
 }}>{Object.entries(modes).filter(([k])=>k!=='screen'||r.media.length).map(([k,v])=><option key={k} value={k}>{v[0]}</option>)}</select></label>
 <label>落点音效<select value={s.cue} onChange={e=>patch({cue:e.target.value})}>{Object.entries({tap:'轻触',hit:'重拍',lift:'上扬',drop:'下落'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
 {s.visual==='screen'&&<><select value={s.asset} onChange={e=>patch({asset:e.target.value})}>{r.media.map(m=><option key={m.name} value={m.name}>{m.path}</option>)}</select><img className="asset" src={url+s.asset}/></>}
 {names.map((name,i)=><label key={i}>{name}<input maxLength={100} value={s.items[i]||''} onChange={e=>update(i,e.target.value)}/></label>)}
 <label>补充文案<input value={s.caption} maxLength={120} onChange={e=>patch({caption:e.target.value})}/></label>
 <details><summary>核对来源 · {[...new Set([s.source,...s.refs])].join(' / ')}</summary>
 <label>主证据<select value={s.source} onChange={e=>patch({source:e.target.value})}>{r.facts.map(f=><option key={f.id} value={f.id}>{f.id} · {f.text.slice(0,62)}</option>)}</select></label>
 {[...new Set([s.source,...s.refs])].map(id=><Fact key={id} repo={r} id={id}/>)}</details>
 </>
}
