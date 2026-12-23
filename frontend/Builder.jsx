import React from 'react'
import {Aperture,CheckCircle2} from 'lucide-react'
import './builder.css'
const labels={init:'准备就绪',build:'构建中',inspect:'发现运行入口',recover:'切换运行方式',observe:'等待界面',setup:'写入演示数据',record:'实拍中',blocked:'实拍受阻',verified:'实拍已核验'}
export function Builder({job,url,pending}){
 const b=job.builder,log=b.events||[],verified=b.verified
 const environment=job.production?.environment||b.environment
 const status=verified?labels.verified:pending?labels[b.stage]||'取材中':job.state==='cancelled'?'已取消':'未通过'
 return <div className="builder">
  <div className="row apart"><b>{verified?<CheckCircle2 size={16}/>:<Aperture size={16}/>}Demo Builder · {status}</b>
   <small>{b.count||0} 段操作　{b.frames||0} 帧原始素材</small></div>
  <details open={pending&&!verified}>
   <summary>{log.at(-1)?.message||'准备启动'}</summary>
   <div className="builder-live">
   {b.monitor&&b.stage!=='setup'?<img alt="最新实拍画面" src={url+'monitor.jpg?v='+b.monitor}/>:null}
   <div>{environment&&<b>{environment.kind}　{environment.entry||environment.image}</b>}
    {log.slice(-7).map(({message},i)=><p key={i}>{message}</p>)}
    <a href={url+'builder.json?download'}>下载拍摄记录</a>
    {verified&&<>　<a href={url+'rushes.json?download'}>查看原始镜头</a></>}
   </div></div>
  </details>
 </div>
}