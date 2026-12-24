'use strict';
const el = id => document.getElementById(id);
let choices = [], timer, running=false;
function link(label,href){const a=document.createElement('a');a.textContent=label;a.href=href;return a}
const nativeProvenance='native-github-single-session';
const shelfCards=new Map();
let shelfOrder='';
const stagedCards=new Map();let stagedItems=[],stagedTicket=0,archivedSet=new Set(),focusStamp=0;
function shortText(value,limit=80){
  if(typeof value!=='string')return '';
  const plain=value.replace(/\s+/g,' ').trim();
  return plain.length>limit?plain.slice(0,limit-1)+'…':plain
}
function attachProofSeeks(item,video,doc){
  const data=doc.cut||{},fps=Number(data.fps),duration=Number(doc.duration);
  if(!Array.isArray(data.nativeDecodedChecks)||!(fps>=1&&fps<=120&&duration>0))return;
  const box=document.createElement('div'),heading=document.createElement('p'),notes=document.createElement('p');
  box.className='proof-seeks';heading.textContent='停在已核验的原生结果';notes.className='proof-seek-note';notes.setAttribute('role','status');
  box.append(heading);const seen=new Set();let generation=0;
  for(const chk of data.nativeDecodedChecks){
    if(!chk||chk.verificationRole||!Number.isInteger(chk.scene)||seen.has(chk.scene)||!Number.isInteger(chk.frame)||chk.frame<0||
      !/^[a-f0-9]{64}$/.test(chk.decodedPatchSha256||'')||Math.abs(chk.seconds-chk.frame/fps)>.045||chk.seconds<0||chk.seconds>=duration)continue;
    seen.add(chk.scene);const t=(chk.frame+.35)/fps,mm=Math.floor(t/60),ss=(t%60).toFixed(1).padStart(4,'0'),clock=mm+':'+ss;
    const button=document.createElement('button'),val=shortText(chk.visibleResult,45),literal=chk.literalText===true;
    button.type='button';button.textContent=clock+' · '+(literal&&val.length<=24?val:'结果 '+seen.size);
    button.title=val;button.setAttribute('aria-label','定位 '+clock+' 的原生结果：'+val);
    button.onclick=()=>{
      const token=++generation;video.pause();notes.textContent='正在定位原画面…';
      const activate=()=>{if(token!==generation)return;const target=Math.min(video.duration-.02,t);
        if(!Number.isFinite(target)||target<0){notes.textContent='暂时无法定位，请用播放器进度条。';return}
        const reveal=()=>{if(token!==generation)return;video.pause();notes.textContent=(literal?'片内可见：':'这里验证的是原生画面变化：')+val;};
        if(Math.abs(video.currentTime-target)<.015)reveal();
        else{video.addEventListener('seeked',reveal,{once:true});video.currentTime=target}
      };
      if(video.readyState>=1)activate();else{video.addEventListener('loadedmetadata',activate,{once:true});video.preload='metadata';video.load()}
    };box.append(button);if(seen.size>=3)break
  }
  if(seen.size){box.append(notes);item.append(box)}
}
function filmCard(rec,staged=false){
  const item=document.createElement('article');item.className='film-card';
  const title=document.createElement('h3'),identity=document.createElement('p'),video=document.createElement('video'),
        summary=document.createElement('p'),links=document.createElement('div');
  const base=(staged?'/staged-media/':'/review-media/')+rec.id+'/';
  title.textContent=shortText(rec.repo.split('/').at(-1));
  identity.className='film-ident';identity.textContent=rec.repo+' · '+rec.duration.toFixed(1)+' 秒 · 1080p';
  video.controls=true;video.playsInline=true;video.preload='none';video.poster=base+'poster.jpg';video.src=base+'film.mp4';
  video.setAttribute('aria-label',rec.repo+' 实拍候选片');
  video.addEventListener('play',()=>{
    for(const other of document.querySelectorAll('#candidateShelf video, #stagedShelf video'))if(other!==video)other.pause()
  });
  summary.className='film-story';summary.textContent='同一次应用会话的原生操作与结果。';
  links.className='links film-links';
  if(staged){
    const badge=document.createElement('p');badge.className='temp-label';badge.textContent='暂存 · 未归档 · 未批准商用';item.append(badge);
    links.append(link('打开暂存 MP4',base+'film.mp4'),link('质检收据',base+'review.json'),link('原生镜头联系图',base+'contact.jpg'));
    const archive=document.createElement('button'),status=document.createElement('p');
    archive.type='button';archive.textContent='正式归档到副本';status.className='copy';status.setAttribute('role','status');
    archive.onclick=async()=>{
      archive.disabled=true;status.textContent='正在校验并复制原母版，不重新拍摄。';
      try{
        const res=await fetch('/api/staged-previews/'+rec.id+'/archive',{method:'POST',headers:{'x-session':token()}});
        if(res.status===409){status.textContent='空间仍不足。可继续原位播放，稍后再归档。';return}
        if(!res.ok){const data=await res.json().catch(()=>({}));throw Error(shortText(data.error,100)||'本机未完成归档')}
        status.textContent='已原样归档。正在更新正式成片架。';await refresh(false)
      }catch(e){status.textContent=e.message+'。暂存母版仍可原位播放。'}
      finally{if(archive.isConnected)archive.disabled=false}
    };
    links.append(archive,status);

  }else{
    links.append(link('下载 MP4',base+'film.mp4?download=1'),link('质检收据',base+'review.json'),link('原生镜头联系图',base+'contact.jpg'));
  }
  item.append(title,identity,video,summary,links);
  fetch(base+'review.json').then(r=>{
    if(!r.ok)throw Error('receipt unavailable');
    return r.json()
  }).then(doc=>{
    if(doc.id!==rec.id||doc.repo!==rec.repo||doc.provenance!==nativeProvenance)return;
    const research=doc.research||{};
    const name=shortText(research.title,48);if(name)title.textContent=name;
    const flow=Array.isArray(research.verifiedWorkflow)?research.verifiedWorkflow.slice(0,3):[];
    const lines=[];
    for(const step of flow){
      const a=(Array.isArray(step.actions)?step.actions:[]).slice(-1)[0];
      const task=shortText(a?.label,38),out=shortText((Array.isArray(step.observedOutput)?step.observedOutput:[])[0],70);
      if(out)lines.push(task&&task!==out?task+'：'+out:out)
    }
    if(lines.length)summary.textContent=lines.join('  →  ');
    attachProofSeeks(item,video,doc);
  }).catch(()=>{});
  return item
}

function updateStagedShelf(){
  const anchor=el('stagedShelf'),items=stagedItems.filter(r=>!archivedSet.has(r.id));
  const ids=new Set(items.map(r=>r.id));
  for(const [id,node] of stagedCards)if(!ids.has(id)){node.querySelector('video')?.pause();node.remove();stagedCards.delete(id)}
  for(let i=0;i<items.length;i++){
    const item=items[i];
    if(!stagedCards.has(item.id))stagedCards.set(item.id,filmCard(item,true));
    const node=stagedCards.get(item.id);
    if(anchor.children[i]!==node)anchor.insertBefore(node,anchor.children[i]||null);
  }
  el('stagedEmpty').hidden=items.length!==0;
}
async function loadStaged(){
  const ticket=++stagedTicket;
  try{
    const response=await fetch('/api/staged-previews',{cache:'no-store'});
    if(!response.ok)throw Error('staged previews unavailable');
    const body=await response.json();if(ticket!==stagedTicket)return;
    const entries=Array.isArray(body.items)?body.items:[];
    const used=new Set();
    stagedItems=entries.filter(r=>{
      if(!r||!(r.technicalCandidate===true&&r.permanentlySaved===false&&r.releaseApproved===false&&r.status==='temporary-preview-not-archived')||
         !(/^[a-f0-9]{16}$/.test(r.id))||!(/^[a-f0-9]{40}$/.test(r.revision))||
         !(/^[a-f0-9]{64}$/.test(r.archiveSha256))||typeof r.repo!=='string'||!r.repo.includes('/')||!Number.isFinite(r.duration)||used.has(r.id))return false;
      used.add(r.id);return true
    });
    el('stagedEmpty').textContent='目前没有可播放的暂存母版。';
    updateStagedShelf();
  }catch{
    if(ticket===stagedTicket&&!stagedCards.size)el('stagedEmpty').textContent='暂时无法读取本机暂存母版，请刷新页面重试。';
  }
}

function updateCandidateShelf(reels){
  const latest=new Map();
  for(const r of reels){
    if(r?.provenance!==nativeProvenance||!(/^[a-f0-9]{16}$/.test(r.id))||
        typeof r.repo!=='string'||!r.repo.includes('/')||!Number.isFinite(r.duration))continue;
    const when=Date.parse(r.created)||0, key=r.repo.toLowerCase();
    if(!latest.has(key)||when>latest.get(key).when)latest.set(key,{rec:r,when});
  }
  const cards=Array.from(latest.values()).sort((a,b)=>b.when-a.when).map(x=>x.rec);
  const order=cards.map(r=>r.id).join(',');
  for(const rec of cards)if(!shelfCards.has(rec.id))shelfCards.set(rec.id,filmCard(rec));
  if(shelfOrder!==order){
    const anchor=el('candidateShelf');
    for(const [id,node] of shelfCards)if(!cards.some(r=>r.id===id)){node.querySelector('video')?.pause();node.remove();shelfCards.delete(id)}
    for(let i=0;i<cards.length;i++){
      const node=shelfCards.get(cards[i].id);
      if(anchor.children[i]!==node)anchor.insertBefore(node,anchor.children[i]||null);
    }
    shelfOrder=order;
  }
  el('shelfEmpty').hidden=cards.length!==0;
  el('shelfEmpty').textContent='还没有通过技术核验并归档的新仓库实拍片。下方任务记录里可查看原因、恢复进度或打开可用的暂存母版。';
}

function show(r){if(!r)return;const origin='/review-media/'+encodeURIComponent(r.id)+'/';
  const v=el('film');if(v.dataset.id!==r.id){v.pause();v.src=origin+'film.mp4';v.poster=origin+'poster.jpg';v.dataset.id=r.id}
  v.hidden=false;el('empty').hidden=true;el('title').textContent=r.repo;
  el('links').replaceChildren(link('下载 MP4',origin+'film.mp4?download=1'),link('镜头对照',origin+'contact.jpg'),link('证据清单',origin+'review.json'));
  el('meta').textContent=r.duration.toFixed(1)+' 秒 · 1920 × 1080 · H.264 + AAC · '+(r.provenance==='native-github-single-session'?'新仓库本次原生实拍，待人工验收':r.provenance==='operator-assisted-cut'?'人工选片版：使用主动提供并核看的录屏，不算纯自动首跑':'旧实拍重剪，非新仓库首跑')}
function desc(){const c=choices.find(x=>x.id===el('source').value);el('sourceInfo').textContent=c?c.takeCount+' 段已验证动作。'+c.opening+'；'+c.closing+'。':'本机没有可用的审片来源。'}
async function refresh(initial){try{const resp=await fetch('/api/reel/status',{cache:'no-store'});if(!resp.ok)throw Error('无法读取本机状态');const s=await resp.json();
  if(initial){choices=s.sources;el('source').replaceChildren(...choices.map(c=>{const o=document.createElement('option');o.value=c.id;o.textContent=c.repo;return o}));desc()}
  const reels=Array.isArray(s.reels)?s.reels:[];
  archivedSet=new Set(reels.filter(r=>r.provenance===nativeProvenance).map(r=>r.id));
  updateCandidateShelf(reels);updateStagedShelf();
  if(initial||!s.task.busy)loadStaged();
  const old=reels.filter(r=>r.provenance==='operator-assisted-cut'||r.provenance==='recut-of-existing-verified-capture');
  const h=el('history');h.replaceChildren();for(const rec of old){const d=document.createElement('div');d.className='row';const b=document.createElement('button');b.textContent='审看';b.onclick=()=>show(rec);d.append(b,document.createTextNode(rec.repo+' · '+new Date(rec.created).toLocaleString()+' · '+(rec.provenance==='operator-assisted-cut'?'人工选片':'历史重剪')));h.append(d)}
  if(!old.length)h.textContent='没有历史重剪或人工选片。';if(old.length&&(initial||running&&!s.task.busy))show(old[0]);
  running=!!s.task.busy;el('render').disabled=running||!choices.length;
  el('live').textContent=running?'正在验证原帧并渲染，完成后可在此播放。':s.task.error?'未出片：'+s.task.error:s.task.done?'已完成，可播放或下载。':'';
  clearTimeout(timer);if(running)timer=setTimeout(()=>refresh(false),1500);
 }catch(e){if(initial&&!shelfCards.size)el('shelfEmpty').textContent='暂时无法读取候选片，请刷新页面重试。';el('live').textContent='状态读取失败：'+e.message; if(running)timer=setTimeout(()=>refresh(false),3000)}}
el('source').onchange=desc;el('render').onclick=async()=>{el('render').disabled=true;try{const res=await fetch('/api/reel/'+encodeURIComponent(el('source').value),{method:'POST',headers:{'x-session':document.querySelector('meta[name=session]').content}});const data=await res.json();if(!res.ok)throw Error(data.error||'渲染请求被拒绝');running=true;await refresh(false)}catch(e){el('live').textContent=e.message;el('render').disabled=false}};refresh(true);
window.addEventListener('focus',()=>{const now=Date.now();if(now-focusStamp>12000){focusStamp=now;refresh(false)}});
const stageCN={release:'核对作者发布包',input:'输入检查',pin:'锁定版本',research:'研究项目用途',capture:'补拍真实连续动作',director:'依据实拍选镜头',edit:'剪辑与配乐',screening:'成片原生结果质检',delivery:'交付待审候选',download:'读取固定版本',build:'构建条件',startup:'启动隔离浏览器',action:'在应用内操作',result:'核对动作反馈'};
const reasonCN={expected_public_github_repository:'需要公开 GitHub 仓库名或链接',only_github_com_is_accepted:'只接受 github.com 的公开仓库',expected_canonical_public_github_url:'链接不能包含凭据、查询、转义或片段',expected_repo_or_full_commit_link:'请输入仓库或完整提交链接',revision_must_be_full_40_hex:'提交链接必须使用 40 位 SHA',invalid_public_branch_name:'分支名格式不支持，请输入公开分支名，例如 feature/new-view',branch_field_requires_repository_root:'指定分支时请在上面填写仓库首页链接，不能同时指定提交或 tree 路径',public_branch_not_found:'找不到该公开分支；未改用默认分支',public_tree_branch_not_found:'此 tree 链接没有准确对应的公开分支；请用仓库首页链接加分支名，或贴完整提交链接',tree_branch_ambiguous_or_subpath:'这个 tree 链接可能是标签或子目录；请用仓库首页链接加分支名',github_default_branch_not_supported:'该仓默认分支名不在支持范围；请贴完整提交链接',invalid_github_reference_response:'GitHub 的引用数据与请求不符，未下载归档',github_unreachable_or_timed_out:'本机无法连接 GitHub',public_repository_not_found_or_private:'无此公开仓库，或仓库为私有',github_rate_or_permission_limit:'GitHub 拒绝了匿名请求或已达到限额',archive_exceeds_12_mib_budget:'快照超过此分支的 12 MiB 上限',disk_reserve_for_snapshot_and_browser:'可用空间不足，未开始下载',repeatable_visible_result:'独立重放确认了可见的真实结果；未生成广告片',action_raised_repeatable_preview_error:'同一真实操作两次都使预览应用报错，没有取到可核实的业务结果',no_repeatable_visible_business_result:'动作或文字没有产生可复现的业务结果',redirect_refused:'拒绝跳转到未经验证的下载地址',archive_digest_mismatch:'归档指纹不匹配'};
Object.assign(reasonCN,{

 snapshot_download_timed_out:'固定提交快照下载超时，应用没有运行。',
 snapshot_transient_retry_exhausted:'固定提交的获取重试没有完成，应用没有运行。',
 snapshot_archive_root_not_revision_bound:'归档根目录与所锁提交不一致，已拒绝打开。',
 cached_snapshot_identity_mismatch:'当前归档与原任务的固定摘要不一致，未运行应用。',
 official_snapshot_connection_failed:'无法接通官方快照源，应用没有运行。',
 narrative_rejected_unsafe_route_attempt:'后续操作尝试触及隔离禁止的请求或页面行为，已停止补拍。',
 no_second_linked_replay_verified_result:'首个可复验反馈之后，还没有核实同一会话里后续的业务结果。',
 candidate_changed_after_clean_launch:'干净重开后未找到同一候选控件，未继续操作。',
 checking_exact_author_release:'只核查同一提交的不可变公开发布，不运行项目脚本。',
 locked_cdnjs_catalogue_and_bytes_not_preflighted:'经典脚本缺官方目录与源码双重摘要证据，未在隔离浏览器运行。',
 official_cdnjs_transport_unavailable:'无法读取 cdnjs 官方固定版本目录或脚本，未放开浏览器联网。',
 cdnjs_publisher_or_source_digest_mismatch:'脚本与正式版本目录或源码声明的摘要不符，已拒绝运行。',
 release_exact_immutable_tag_not_found:'这个精确提交没有可核验的不可变正式发布，未换版本。',
 release_api_unavailable:'无法查询作者发布记录，原源码任务未改变。',
 official_release_download_unavailable:'找到候选发布记录，但官方未返回可核验的浏览器包。',
 verified_author_release_candidate_not_a_source_build:'正式发布包已隔离实拍并通过技术审片。不是从源码构建，也不计自动首跑。',
 restart_from_the_parent_source_receipt:'请回到原始源码任务，重新选择恢复路径。',
 project_requires_declared_offline_build:'找到了项目声明的构建流程，但没有能直接拍摄的正式页面；副本没有在本机执行该项目的构建脚本。',
 project_requires_isolated_service:'项目声明了服务部署；当前副本没有可验证的离线正式入口，不会把服务端模板当成可运行应用。',
 only_reference_pages_not_product:'只找到原型、模板或参考页面，没有可自动确认的应用入口。',
 prototype_not_product_entry:'该路径是原型或设计稿，没进入浏览器拍摄。',
 legal_reference_is_not_product_entry:'这是政策或使用条款的参考文档，不是可以操作的产品入口。',
 unrendered_template_not_product_entry:'页面源码包含未渲染的服务端模板，没进入拍摄。',
 visible_unrendered_template_after_load:'页面打开后仍显示模板指令，未尝试操作。',
 server_rendering_required_for_html_fragment:'这是服务端 HTML 片段，不是独立产品页。',
 build_preprocessing_required_for_html:'这是正式应用的源码入口，但包含尚未展开的构建指令。',
 bundled_fragment_not_product_entry:'这是打包时被嵌入的片段，不是可独立操作的应用。',
 test_recording_not_product_entry:'这是浏览器测试步骤文件，不是可运行的产品。',
 example_not_selected_automatically:'这是示例或文档页面，未当成产品主页。',
 redirect_shell_is_not_product_entry:'这是跳转页，不是当前归档里的应用。',
   required_static_module_url_not_pinned_to_asset:'启动模块引用了未固定的远端脚本。请使用把前端依赖一起打包的离线版本；当前只会显示页面外壳，所以没有启动取证。',
  required_static_module_missing_from_entry_assets:'页面引用的启动模块不在这份入口的文件里。请使用包含完整前端构建产物的版本。',
  required_static_module_bare_specifier_unmapped:'启动依赖没有可验证的本地解析。请先打包依赖，或提供指向仓库内文件的浏览器导入映射。',
  tailwind_inline_event_handler_unverified:'已找到应用入口，但当前无法可靠重建这份含内联交互的样式。请提供项目随附的本地 CSS 构建版本。',
 tailwind_executable_inline_script_unverified:'已找到应用入口，样式声明和业务脚本混在一起，无法安全地仅替换样式。请使用带本地 CSS 的版本。',
 tailwind_local_compiler_unavailable:'需要已验证的本地样式编译器，或者由项目提供现成的本地 CSS。',
 tailwind_class_facts_unavailable:'前端样式无法从提交内容完整核对，请使用带本地 CSS 的构建版本。',
 no_entry_with_bundled_dependencies:'没有找到依赖完整的离线应用入口。',
 checking_pinned_browser_dependencies:'检查 npm 锁里公开发布的浏览器依赖，不运行项目安装脚本。',
 offline_typescript_browser_package_requires_trusted_pin_download:'这个入口需要尚未核验的公开浏览器依赖，未在拍摄器中联网加载。',
 offline_typescript_public_browser_package_not_admitted:'该依赖未通过离线浏览器核验，未加载。',
 offline_typescript_official_npm_connection_failed:'无法连接 npm 官方源；没有切换到镜像或跳过哈希核验。',
 no_visible_application_workspace:'文档已加载，但未找到真正可见的应用工作区',
 ready_preview_document_identity_mismatch:'没有核实这个预览仍是固定提交中的原始入口。',
 ready_preview_entry_changed:'操作使页面离开了原始预览入口；这次动作不能作为原产品证据。',
 ready_preview_document_changed_before_result:'结果出现前，浏览器中的原始文档已更换；未把它剪成产品结果。',
 ready_preview_replays_not_bound_to_entry:'三次独立验证没有落在同一个固定入口；已保留失败记录。',
 source_preview_evidence_is_not_bound_to_entry:'不能把准备续拍的证据核对到唯一的已验证入口。',
 ready_preview_contract_missing:'已有动作记录，但缺少同一入口的完整复验，未进入成片。',
 unexpected_or_unpinned_narrative_runner_version:'这份录像的采集版本或凭据无法完整复验；原录像保留，不继续用它生成影片。',
 historical_fixed_archive_not_available:'旧录像对应的固定源码归档缺失或字节不符，原任务记录仍在。',
 historical_seed_capture_not_available:'任务的原始取证录像缺失或校验不符，未替换成其他画面。',
 historical_independent_frames_not_available:'旧任务的空操作或独立复验截图缺失或校验不符，未重用这段录像。',
 no_supported_safe_native_action:'应用打开了，但没有找到受支持且可安全验证的动作。'
});
const explain=x=>reasonCN[x]||x||'';

const token=()=>document.querySelector('meta[name=session]').content;
async function sendClip(id,file,role){
  if(!file)throw Error('请选择本地录屏');if(file.size>24*1024*1024)throw Error('录屏超过 24 MiB，未上传');
  let result;for(let n=0;n<2;n++){result=await fetch('/api/diagnosis/'+id+'/recording?role='+encodeURIComponent(role),{method:'POST',headers:{'content-type':file.type||'application/octet-stream','x-session':token()},body:file});if(result.ok||result.status!==400)break;await new Promise(r=>setTimeout(r,450))}
  const b=await result.json();if(!result.ok)throw Error(b.error||'录屏保存失败');return b;
}
el('qualificationPanel').ontoggle=async function(){
 if(!this.open)return;const box=el('qualificationList');box.textContent='正在读取本机验收结果…';
 try{const q=await fetch('/api/qualification',{cache:'no-store'}).then(r=>r.json());box.replaceChildren();
 for(const set of q.sets){const details=document.createElement('details'),sum=document.createElement('summary');const name=({blind:'预登记组（见历史标记）',independent:'独立新留出',positive:'已知支持类别正向对照',regression:'既有项目回归'})[set.group]||'已登记';
 sum.textContent=set.tag.toUpperCase()+' · '+name+' · 技术候选 '+set.passed+'/'+set.denominator;details.append(sum);
 for(const r of set.cases){const p=document.createElement('p');let state=r.technicalCandidate?'已出待审候选':r.status==='not_started_resource_gate'?'资源门槛：未实际执行':r.status==='registered'?'已登记，未完成':r.status==='running'?'运行中':r.status==='partial'?'素材部分验证，未出片':'未出片';
 p.textContent=r.repo+' @ '+r.revision.slice(0,9)+' · '+state+(r.sourceHistory.includes('regression')?'（已见样本回归）':'')+(r.stage?' · '+(stageCN[r.stage]||r.stage):'');if(r.id)p.append(document.createTextNode(' · '),link('任务证据','/diagnosis/'+r.id+'/receipt.json'));if(r.nativeCandidate)p.append(document.createTextNode(' · '),link('到成片','/review-media/'+r.nativeCandidate+'/film.mp4'));details.append(p)}
 box.append(details)}if(!q.sets.length)box.textContent='还没有完成预登记的公开测试。'}catch{box.textContent='暂时无法读取本机验收清单。'}
};

function researchCard(item){
 const p=item.projectCard||{},box=document.createElement('details'),title=document.createElement('summary');title.textContent='看产品理解与拍摄依据';box.append(title);
 function line(k,v){if(!v)return;const a=document.createElement('p'),b=document.createElement('strong');b.textContent=k+'：';a.append(b,document.createTextNode(v));box.append(a)}
 line('项目',p.title);line('作者描述（不是实拍证明）',p.documentedPosition);if(p.runtimeReadiness){const a=p.runtimeReadiness;line('归档里的前端线索',(a.declaredFrontend||[]).join('、'));line('后端依赖线索（不等于运行证明）',(a.backendIndicators||[]).join('、'));line('归档内的静态入口',(a.staticEntryHints||[]).join('、'))}
 for(const [label,ref] of [['作者提到的困难',p.documentedFriction],['作者明确的使用人群',p.documentedAudience]])if(ref)line(label,ref.excerpt+'（'+ref.source+':'+ref.line+'）');
 if(p.mainStory){const s=p.mainStory;line('镜头中的起点',s.startingState);line('同一会话的操作',s.operationSequence.map(group=>group.join('、')).join(' → '));line('已看到的结果',s.endingState.join('、'))}
 else line('目前能证明的范围','文档用途未由完整连续镜头证实，不能据此作广告承诺。');
 if(item.automaticGapRetries||item.captureRetries)line('补拍','沿用原始归档与首个已验证动作，旧镜头和失败记录未覆盖。');
 return box
}
function recordingActions(root,did,clip){
 const part=document.createElement('section'),text=document.createElement('p'),actions=document.createElement('div'),path='/api/diagnosis/'+did+'/recording/'+clip.id+'/assessment';
 part.className='row';part.append(link('查看用户原始录屏 · '+clip.duration+' 秒','/user-footage/'+did+'/'+clip.id),text,actions);root.append(part);
 const action=(label,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;actions.append(b);return b};
 async function start(mode){actions.replaceChildren();text.textContent='正在准备…';try{const r=await fetch(path,{method:'POST',headers:{'content-type':'application/json','x-session':token()},body:JSON.stringify(mode==='cut'?{mode,reviewed:true}:{mode})});const a=await r.json();if(!r.ok)throw Error(a.error||'未受理');await refresh()}catch(e){text.textContent=e.message;action('刷新录屏状态',refresh)}}
 async function refresh(){if(!part.isConnected)return;try{const r=await fetch(path,{cache:'no-store'}),a=await r.json();if(!r.ok)throw Error(a.error);actions.replaceChildren();const m=a.match||{};
 if(['running','queued'].includes(a.state)){text.textContent=a.operation==='cut'?'单独渲染用户选片版，原自动版不变。':'正在对比同一任务的原生动作前后画面。';setTimeout(refresh,1300);return}
 text.textContent=(a.error?a.error+' ':'')+(m.message||'尚未对比。只有同一任务、原生动作前后与中间变化均能复核的本地 MP4，才可人工选用。');
 if(m.status==='matched'){text.textContent+=' 对应第 '+(m.matchedStep+1)+' 段，录屏 '+m.startSec.toFixed(2)+'–'+m.endSec.toFixed(2)+' 秒。录屏不证明其来源、授权或业务结果。';action('我已核看，另剪一版',()=>start('cut'))}
 if(a.assistedCandidate)actions.append(link('查看人工选片版','/review-media/'+a.assistedCandidate+'/film.mp4'),document.createTextNode(' · '),link('查看选片来源与质检单','/review-media/'+a.assistedCandidate+'/review.json'));
 action(m.status?'重新比对':'比对原生动作',()=>start('compare'));
 }catch(e){text.textContent=e.message}}
 refresh()
}
async function recoveryEntries(zone,item){
 if(item.sourceClass!=='public-github'||item.recoveryMode==='author-browser-release'||!item.archiveSha256||!['failed','partial'].includes(item.status))return;
 try{
  const response=await fetch('/api/diagnosis/'+item.id+'/entry-options',{cache:'no-store'});
  if(!response.ok)return;
  const b=await response.json();if(!zone.isConnected||!Array.isArray(b.items))return;
  const entries=b.items.filter(v=>v&&/^[a-f0-9]{16}$/.test(v.id)&&typeof v.entry==='string'&&v.staticStatus==='offline-static-preflight').slice(0,4);
  if(!entries.length)return;
  const label=document.createElement('label'),pick=document.createElement('select'),text=document.createElement('p'),
        run=document.createElement('button'),feedback=document.createElement('p');
  pick.id='entry-choice-'+item.id;label.htmlFor=pick.id;label.textContent='从固定归档选择另一个入口';
  text.className='copy';text.textContent='这里只列离线静态预检通过的入口，不代表已运行或出片。会保留原失败记录，另开同一提交的指定入口任务，不计自动首跑。';
  feedback.setAttribute('role','status');run.type='button';run.textContent='用选定入口继续';
  for(const e of entries){const option=document.createElement('option');option.value=e.id;option.textContent=e.entry;pick.append(option)}
  run.onclick=async()=>{
    run.disabled=true;pick.disabled=true;feedback.textContent='正在核对同一个固定归档。';
    try{
      const op=await fetch('/api/diagnosis/'+item.id+'/resume-entry',{method:'POST',headers:{'x-session':token(),'content-type':'application/json'},body:JSON.stringify({option:pick.value})});
      const msg=await op.json();if(!op.ok)throw Error(msg.error||'这个入口不能继续。');
      feedback.textContent='已开始指定入口任务，原记录保留。';await pollDiag()
    }catch(e){feedback.textContent=e.message;run.disabled=false;pick.disabled=false}
  };
  zone.replaceChildren(label,pick,text,run,feedback);
 }catch{}
}

function addFootageTools(row,item){
 if(!FAILURE_DID.test(item.id||''))return;
 const allowFootage=footageAllowed(item);
 if(!allowFootage&&!hasArchive(item)&&!(item.stage==='download'&&pinnedDiagnosisLink(item)))return;
 const id=item.id,wrap=document.createElement('details'),summary=document.createElement('summary');
 summary.textContent=allowFootage?'恢复已有进度 / 可选补充录屏':'查看同一来源的恢复选项';
 wrap.append(summary);
 const role=document.createElement('select');for(const [v,t] of [['result','缺失的结果'],['action','缺失的操作'],['context','补充场景']]){const op=document.createElement('option');op.value=v;op.textContent=t;role.append(op)}
 const file=document.createElement('input');file.type='file';file.accept='video/mp4,video/quicktime,video/webm';const msg=document.createElement('p'),save=document.createElement('button');save.type='button';save.textContent='保存本地录屏';
 save.onclick=async()=>{try{save.disabled=true;const b=await sendClip(id,file.files[0],role.value);file.value='';msg.replaceChildren(document.createTextNode('已保存用户来源，未当作自动验证。 '),link('查看补充镜头','/user-footage/'+id+'/'+b.id));recordingActions(existing,id,b)}catch(e){msg.textContent=e.message}finally{save.disabled=false}};
 const existing=document.createElement('div'),entries=document.createElement('div');let loaded=false,checkedEntries=false;
 wrap.ontoggle=async()=>{if(!wrap.open)return;
 if(!checkedEntries){checkedEntries=true;recoveryEntries(entries,item)}
 if(loaded||!allowFootage)return;try{const b=await fetch('/api/diagnosis/'+id+'/recordings').then(r=>r.json());if(Array.isArray(b)){for(const x of b)recordingActions(existing,id,x);loaded=true}}catch{}};
 if(manualAuthorAllowed(item)){
   const release=document.createElement('button');release.type='button';release.textContent='试同提交的作者浏览器发布包';
   release.onclick=async()=>{release.disabled=true;msg.textContent='正在核对作者公开发布包。原失败不变，不计自动首跑。';
     try{const res=await fetch('/api/diagnosis/'+id+'/resume-release',{method:'POST',headers:{'x-session':token()}});
       if(!res.ok)throw Error((await res.json()).error||'无法核对作者发布包。');await pollDiag()}
     catch(e){msg.textContent=e.message;release.disabled=false}
   };
   wrap.append(release,proofLine('这是独立的备用入口。即使成功出片，也不会记为已从源码构建。'));
 }
 wrap.append(entries);
 if(allowFootage)wrap.append(proofLine('录屏为可选补充，单独保留来源，不是进入自动流程的条件。'),role,file,save,existing);
 wrap.append(msg);

  if(!['candidate','author_candidate','working'].includes(item.status)&&item.recoveryMode!=='author-browser-release'){
    const b=document.createElement('button');b.type='button';
    if(item.stage==='download'&&!hasArchive(item)&&pinnedDiagnosisLink(item)){
      b.textContent='填写同一提交的链接';
      b.onclick=()=>{
        const field=el('repoUrl');
        const branch=el('repoBranch');if(branch)branch.value='';
        if(field){field.value=pinnedDiagnosisLink(item);field.focus();}
        msg.textContent='已填同一提交。确认链接后手动开始；没有提交任务，也未上传任何文件。';
      };
      wrap.append(b,proofLine('尚无原归档可复用。这里仅填写同一提交的链接，旧任务不变。'));
    }else if(hasArchive(item)){
      b.textContent='按同一归档恢复';
      b.onclick=async()=>{try{
        b.disabled=true;
        const res=await fetch('/api/diagnosis/'+id+'/resume',{method:'POST',headers:{'x-session':token()}});
        if(!res.ok)throw Error(explain((await res.json()).error));
        await pollDiag();
      }catch(e){msg.textContent=e.message;b.disabled=false}};
      wrap.append(b);
    }
  }
 row.append(wrap);
}
const FAILURE_DID=/^diag-[a-f0-9]{18}$/;
const FAILURE_IMAGE=/^[a-f0-9]{64}$/;

const FULL_REV=/^[a-f0-9]{40}$/;
const PUBLIC_REPO=/^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
function pinnedDiagnosisLink(item){
 if(!PUBLIC_REPO.test(item?.repo||'')||item.repo.endsWith('.')||item.repo.includes('..')||!FULL_REV.test(item?.revision||''))return '';
 return 'https://github.com/'+item.repo+'/tree/'+item.revision;
}
function hasArchive(item){return FAILURE_IMAGE.test(item?.archiveSha256||'')&&!!pinnedDiagnosisLink(item);}
function footageAllowed(item){
 return hasArchive(item)&&!['pin','download','build','startup','release'].includes(item.stage)&&
  !['working','awaiting_checkpoint'].includes(item.status);
}
function manualAuthorAllowed(item){
 return item.sourceClass==='public-github'&&item.recoveryMode!=='author-browser-release'&&item.status==='failed'&&
  ['build','startup'].includes(item.stage)&&hasArchive(item)&&!item.singleActionVerified&&
  item.automaticRecovery?.schema!=='studio/automatic-recovery/v1';
}
function recoverySummary(item){
 const reason=item.reason;
 if(item.stage==='pin'&&!hasArchive(item))return '未能锁定公开提交；没有下载归档，也没有启动应用。可按原地址和分支重试。';
 if(item.stage==='download'&&!hasArchive(item)&&pinnedDiagnosisLink(item))return '提交已固定，归档未取全。没有启动应用；可按同一提交重新获取。';
 if(['build','startup'].includes(item.stage)&&item.automaticRecovery?.schema!=='studio/automatic-recovery/v1')
  return (item.stage==='build'?'源码构建未通过。':'应用启动未通过。')+'原始记录保留；这条记录没有自动兜底结果。';
 if(reason==='narrative_rejected_unsafe_route_attempt')return '后续动作触发隔离规则，没有完成业务结果。原任务和已核验证据保留。';
 if(reason==='candidate_changed_after_clean_launch')return '初次看到候选控件，但从干净会话重新打开时未能定位同一控件。';
 if(item.stage==='result'&&!item.singleActionVerified)return '尝试了操作，但没有独立验证出业务结果。';
 if(item.status==='partial')return '原任务和已有证据已保留；展开详情查看已保留内容和可复用阶段。';
 return '';
}
function validPreviewEntry(value){
 return typeof value==='string'&&value.length>0&&value.length<=239&&
  !/[\\:?#%\u0000-\u001f\u007f]/.test(value)&&
  value.split('/').every(part=>part.length>0&&part!=='.'&&part!=='..');
}
function previewSummary(item){
 const h=item.previewHealth;
 if(!hasArchive(item)||!h||h.archiveSha256!==item.archiveSha256||!validPreviewEntry(h.entry)||
    h.httpStatus!==200||h.visibleWorkspace!==true||h.backendVerified!==false)return '';
 if(h.schema==='studio/ready-preview/v2'&&h.adapter==='isolated-static-browser'&&
    h.exactArchiveDocument===true&&h.sameOriginDocument===true&&h.safeDocumentChecks===true&&
    /^[a-f0-9]{24}$/.test(h.documentStamp||'')&&item.singleActionVerified===true&&
    (!item.selectedEntry||h.entry===item.selectedEntry))
   return '已验证同一归档的隔离浏览器入口：'+proofText(h.entry,100)+'。只验证了浏览器页面，未运行后端。';
 if(h.schema==='studio/ready-preview/v1')
   return '历史记录曾打开页面：'+proofText(h.entry,100)+'。旧记录未核定该页面是产品入口，未验证后端。';
 return '';
}
function observedPreviewSummaries(item){
 const p=item.observedPreviews;
 if(!hasArchive(item)||!p||p.schema!=='studio/observed-preview/v1'||p.archiveSha256!==item.archiveSha256||
    p.backendVerified!==false||!Array.isArray(p.entries)||p.entries.length>6)return [];
 return p.entries.filter(e=>e&&validPreviewEntry(e.entry)&&
    Number.isSafeInteger(e.visibleNodes)&&e.visibleNodes>=0&&e.visibleNodes<=10000&&
    Number.isSafeInteger(e.eligiblePlans)&&e.eligiblePlans>=0&&e.eligiblePlans<=10000)
  .slice(0,3).map(e=>'浏览器探测打开：'+proofText(e.entry,100)+'。仅证明该页面打开，未验证产品动作或后端。');
}
function automaticProgress(item){
 const r=item?.automaticRecovery;if(!r||r.schema!=='studio/automatic-recovery/v1')return '';
 const a=r.authorPreview?.status,p=r.partialAction?.status,m=r.editorial?.status;
 if(a==='checking')return '主流程未通过，正在自动核对同一提交的作者发布包';
 if(p==='checking')return '主流程未通过，正在保留可复验的单项动作';
 if(m==='checking')return '主流程未通过，正在从同一提交查找授权界面素材';
 if(m==='rendering')return '主流程未通过，正在制作无实机证明的静音资料片';
 if(a==='candidate')return '源流程未通过，已有独立的作者发布包实拍候选';
 if(p==='candidate')return '完整流程未验证，已保留单项动作证据';
 if(m==='candidate')return '主流程未通过，已有备用静音资料片';
 if(m==='preserving-material')return '主流程未通过；正在保留授权截图与署名';
 if(m==='material')return '主流程未通过；已保存授权原始画面的审阅图';
 if((m==='no-material'||m==='unavailable')&&checkedSourceBrief(item))return '未生成影片；已保存固定源码、可核来源和失败阶段';
 if(m==='no-material')return '主流程未通过；自动兜底未找到足够授权素材';
 if(m==='unavailable')return '主流程未通过；自动兜底未产出可核验资料片';
 return '';
}
function exactDiagnosis(doc,item,kind){
 if(!doc||typeof doc!=='object'||doc.repo!==item.repo||doc.revision!==item.revision)return false;
 if((doc.archiveSha256||null)!==(item.archiveSha256||null))return false;
 if(kind==='receipt')return doc.id===item.id&&doc.schema==='studio/public-github-diagnosis/v1'&&
     doc.status===item.status&&doc.stage===item.stage&&doc.reason===item.reason;
 if(kind==='trial')return doc.runId===item.id&&doc.schema==='launchkit.offline_trial/v1';
 if(kind==='narrative')return doc.id===item.id&&doc.schema==='launchkit.narrative_capture/v1';
 return doc.id===item.id&&doc.schema==='launchkit.diagnosis_context/v1'&&doc.stage===item.stage&&doc.reason===item.reason;
}
async function diagnosisJson(path,budget,hashBytes=false){
 const r=await fetch(path,{cache:'no-store'});
 if(!r.ok)return null;
 const size=r.headers.get('content-length');
 if(size&&Number(size)>budget)return null;
 const bytes=await r.arrayBuffer();
 if(bytes.byteLength>budget)return null;
 const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
 let sha='';
 if(hashBytes&&globalThis.crypto?.subtle){
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  sha=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
 }
 return {value,sha};
}
function narrativeBound(candidate,receipt,trial){
 if(!candidate||!trial?.sha||!exactDiagnosis(candidate.value,receipt,'narrative'))return false;
 const q=candidate.value;
 return q.trialSha256===trial.sha&&q.trialRunnerSha256===trial.value.runnerSha256&&
    (!receipt.narrativeSha256||candidate.sha===receipt.narrativeSha256);
}
function listedNarrativeSteps(r,n){
 const steps=n?.steps;
 const clip=n?.clip;
 if(!Array.isArray(steps)||!steps.length||steps.length>3||r.capturedSteps!==steps.length||
      clip?.file!=='take00.clip'||!FAILURE_IMAGE.test(clip?.sha256||''))return 0;
 return steps.every(x=>Number.isInteger(x.rawCDPFrames)&&x.rawCDPFrames>=1)?steps.length:0;
}
function appendDiagnosisContext(body,item,receipt,trial,narrative,index){
 const label=sourceBranchLabel(receipt);if(label)body.append(proofLine(label));
 if(pinnedDiagnosisLink(item)){
  body.append(proofLine('固定提交：'+item.revision));
  if(item.archiveSha256)body.append(proofLine(
    (index?.archiveBound===true?'已核实本地归档：':'原任务记录的归档摘要：')+item.archiveSha256.slice(0,16)+'…'));
 }
 if(!hasArchive(item)){
  if(item.stage==='download')body.append(proofLine('没有归档、没有启动浏览器，不缺录屏；先重新获取同一提交。'));
  return;
 }
 const g=trial?.value;
 const n=narrative?.value;
 if(g?.status==='verified'&&receipt.singleActionVerified===true){
   const seed=(Array.isArray(g.evidence)?g.evidence:[]).find(q=>Array.isArray(q?.matched)&&q.matched.some(x=>typeof x==='string'));
   const text=proofText(seed?.matched?.[0],130);
   if(text)body.append(proofLine('已独立核实的反馈：'+text+'。单项反馈，不是完整成片。'));
 }
 const declared=listedNarrativeSteps(receipt,n);
 const checked=index?.savedSegments;
 if(Number.isInteger(checked)&&checked>0&&checked===declared){
   body.append(proofLine('已核实保存 '+checked+' 段原生动作；原片段留在旧任务。'));
 }else if(declared&&typeof checked!=='number'){
   body.append(proofLine('连续取证收据记录 '+declared+' 段已保存的原生片段。当前工作台未复核片段文件，保留原记录。'));
 }else if(declared){
   body.append(proofLine('收据记有原生片段，但未能核对文件，不作为可复用素材。'));
 }else if(n&&(!Array.isArray(n.steps)||n.steps.length===0)){
   body.append(proofLine('没有保存可作为连续镜头的片段。'));
 }
 if(n){
   for(const e of (Array.isArray(n.experiments)?n.experiments:[]).filter(x=>x?.ok===false).slice(0,3)){
     const where=proofText(e.target,90);
     const why=proofText(explain(e.reason),170);
     if(where&&why)body.append(proofLine('后续尝试「'+where+'」：'+why));
   }
   body.append(link('查看同一任务的连续取证记录','/diagnosis/'+item.id+'/narrative.json'));
 }
 const how=index?.resumeMode;
 const hint=({
  'reuse-verified-stage':'恢复会复用同一归档和已核验入口；从该阶段重新采集，不从断开那一秒续录。',
  'replay-pinned-archive':'恢复会重放同一归档；旧取证和失败记录保留；不会拿不兼容的旧镜头直接拼接。',
  'recheck-saved-film':'恢复会用同一归档和保存的证据重试后段；如旧版本不兼容，保留原记录并报告。',
  'capture-retries-exhausted':'本次自动补拍次数已用完，原证据仍可查看。',
  'not-available':'当前未能确认同一归档或安全的恢复路径。不要换版本冒充原任务恢复。'
 })[how];
 if(hint)body.append(proofLine(hint));
 else body.append(proofLine('恢复使用原任务的固定归档，系统会复核可复用阶段；旧收据保留，不从断开的原秒数续录。'));
}
const failureDetails=new Map();
let showFixtureHistory=false,diagnosisHistory=[],diagnosisQuery='';
function isFixtureDiagnosis(item){
 return !!item&&(item.sourceClass==='synthetic-local-fixture'||item.status==='fixture_capture_only'||item.reason==='fixture_capture_only');
}
function diagnosisLabel(item){
 if(item.status==='author_candidate')return '作者发布包成片 · 非源构建 · 不计首跑';
 if(item.status==='fixture_candidate')return '合成回归已编码 · 未入正式库';
 if(item.status==='fixture_capture_only'||item.reason==='fixture_capture_only')return '合成取证完成 · 未渲染';
 if(item.status==='staged')return '临时母版可看，尚未正式归档';
 if(item.status==='candidate')return '成片候选 · 非商用批准';
 if(item.status==='partial')return '素材已留存 · 尚缺关键镜头';
 if(item.status==='verified')return '已验证单项反馈 · 非成片';
 if(item.status==='awaiting_checkpoint')return '上次执行待确认';
 if(item.status==='interrupted')return '上次执行已中断';
 if(item.status==='failed'&&item.stage==='action')return '\u672a\u901a\u8fc7 \u00b7 \u64cd\u4f5c\u8d44\u683c\u68c0\u67e5';
 if(item.status==='failed')return '未通过 · '+(stageCN[item.stage]||item.stage||'内置流程');
 return item.status==='working'?'处理中':'没有完成记录';
}
function proofText(value,max=130){
 return typeof value==='string'?value.replace(/\s+/g,' ').trim().slice(0,max):'';
}
function proofLine(text){
 const p=document.createElement('p');p.textContent=text;return p;
}
function attemptSteps(value){
 const labels={click:'点击',fill:'填写',enter:'按回车',toggle:'切换勾选',adjust:'调整',
               select:'选择',choose:'选择',seedfile:'选取内置样例',choose_sample:'通过本地选择器导入样例',
               paste_sample:'填入内置样例'};
 return (Array.isArray(value)?value:[]).slice(0,6).map(x=>{
   if(!x||typeof x!=='object')return '';
   const action=Object.hasOwn(labels,x.op)?labels[x.op]:'操作';
   const label=proofText(x.label,75);
   return label?action+'「'+label+'」':action;
 }).filter(Boolean).join(' → ');
}
function listedFrame(stored,slot,role){
 const m=stored&&stored[role];
 return !!(m&&m.file==='reject-'+String(slot).padStart(2,'0')+'-'+role+'.jpg'&&
           typeof m.sha256==='string'&&FAILURE_IMAGE.test(m.sha256));
}
function failureFramePath(id,slot,role){
 return '/diagnosis/'+encodeURIComponent(id)+'/attempt-frame/'+slot+'/'+role+'.jpg';
}
function loadAttemptFrame(path,description){
 return new Promise((resolve,reject)=>{
   const image=document.createElement('img');
   image.width=360;image.style.maxWidth='100%';image.decoding='async';image.alt=description;
   image.onload=()=>resolve(image);image.onerror=()=>reject(Error('截图不可用'));
   image.src=path;
 });
}
async function appendFailurePair(target,id,slot,stored){
 const note=proofLine('正在核对该入口留存的原生对照…');
 target.append(note);
 try{
   const phases=[['before','动作尝试前'],['observed','动作尝试后的观察画面']];
   const images=await Promise.all(phases.map(([role,label])=>loadAttemptFrame(failureFramePath(id,slot,role),label)));
   note.textContent='这是该入口留存的首组未通过对照。记录没有把这一对图片标到某一次尝试；图中看到控件不代表操作成功。';
   const pair=document.createElement('div');pair.style.display='grid';
   pair.style.gridTemplateColumns='repeat(auto-fit,minmax(min(100%,230px),1fr))';pair.style.gap='0.6rem';
   for(const [i,im] of images.entries()){
     const figure=document.createElement('figure');figure.style.margin='0';
     const caption=document.createElement('figcaption');caption.textContent=phases[i][1];
     figure.append(im,caption);pair.append(figure);
   }
   target.append(pair);
   const other=document.createElement('p');
   for(const [role,label] of [['hover','打开阴性对照'],['replay','打开独立复验画面']]){
     if(listedFrame(stored,slot,role))other.append(link(label,failureFramePath(id,slot,role)),document.createTextNode(' '));
   }
   if(other.childNodes.length)target.append(other);
 }catch{
   note.textContent='这一组前后截图未能一起通过完整性检查或已不可用，因此不展示。';
 }
}
function failureDisclosure(item){
 if(!FAILURE_DID.test(item.id)||!['failed','partial'].includes(item.status)||item.nativeCandidate||item.stagedCandidate)return null;
 const fingerprint=JSON.stringify([item.status,item.stage,item.reason,item.revision,item.archiveSha256]);
 const known=failureDetails.get(item.id);
 if(known&&known.fingerprint===fingerprint)return known.node;
 const details=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div');
 summary.textContent='看为什么没有成片';details.append(summary,body);
 failureDetails.set(item.id,{fingerprint,node:details});
 let pending=false,loaded=false;
 async function reveal(){
   if(!details.open||pending||loaded)return;
   pending=true;
    const stage=proofText(item.stage,60);
    const stageLabel=proofText(stageCN[stage]||stage,65)||'未记录';
    const why=proofText(explain(item.reason||''),180);
    const head=()=>proofLine('任务停在：'+stageLabel+(why?'。记录原因：'+why:'。'));
    body.replaceChildren(head());
    try{
      const prefix='/diagnosis/'+encodeURIComponent(item.id)+'/';
      const data=await diagnosisJson(prefix+'receipt.json',145000);
      if(!data||!exactDiagnosis(data.value,item,'receipt'))throw Error('来源无法绑定');
      const receipt=data.value;
      if(!hasArchive(receipt)){
        appendDiagnosisContext(body,item,receipt,null,null,null);
        loaded=true;
        return;
      }
      const trialData=await diagnosisJson(prefix+'trial.json',1048576,true);
      const linked=trialData&&exactDiagnosis(trialData.value,receipt,'trial')&&
        FAILURE_IMAGE.test(receipt.receiptSha256||'')&&trialData.sha===receipt.receiptSha256;
      const [later,ready]=await Promise.all([
        linked&&receipt.singleActionVerified===true?diagnosisJson(prefix+'narrative.json',1048576,true):null,
        diagnosisJson('/api/diagnosis/'+encodeURIComponent(item.id)+'/recovery-context',12000),
      ]);
      const readable=narrativeBound(later,receipt,linked?trialData:null)?later:null;
      const index=ready&&exactDiagnosis(ready.value,receipt,'context')?ready.value:null;
      appendDiagnosisContext(body,item,receipt,linked?trialData:null,readable,index);
      if(!linked){
        body.append(proofLine('这次没有能用任务摘要核对的原始浏览器判定，不展示截图或未绑定的镜头。'));
        loaded=true;
        return;
      }
      const trial=trialData.value;
      body.append(proofLine('下方记录了原始入口及动作尝试。未通过的对照仅用来核对画面，不算业务结果。'));
     const tri=trial.entryTriage;
     if(tri?.schema==='studio/entry-triage/v1'&&Array.isArray(tri.rows)){
       const rejected=tri.rows.filter(e=>e&&e.allow!=='automatic').slice(0,4);
       if(rejected.length)body.append(proofLine('拍摄前排除的页面（这些页面没用来证明产品能力）：'));
       for(const r of rejected){
         const name=proofText(r.path,140), why=proofText(explain(r.reason),145);
         if(name&&why)body.append(proofLine(name+'：'+why));
       }
     }
     const groups=Array.isArray(trial.runs)?trial.runs.slice(0,4):[];
     let shown=0,pairs=0;
     for(const [i,g] of groups.entries()){
       if(!g||typeof g!=='object')continue;
       const section=document.createElement('section'),slot=i+1;
       const entry=proofText(g.entry,180), heading=document.createElement('strong');
       heading.textContent='入口 '+slot+'：'+(entry||'原记录未标明');
       section.append(heading);shown++;
       if(g.moduleLocation&&typeof g.moduleLocation==='object'){
         const from=proofText(g.moduleLocation.importer,132),name=proofText(g.moduleLocation.requested,132);
         if(from&&name)section.append(proofLine('停止的模块依赖：'+from+' → '+name));
       }
       const tries=Array.isArray(g.attempts)?g.attempts.slice(0,4):[];
       if(!tries.length){
         const pre=proofText(explain(g.reason||''),130);
         section.append(proofLine(pre?'没有可展示的动作尝试。记录：'+pre:'未留存可展示的动作尝试。'));
       }else{
         const list=document.createElement('ol');
         for(const att of tries){
           if(!att||typeof att!=='object')continue;
           const row=document.createElement('li');
           const steps=attemptSteps(att.steps);
           const noted=proofText(explain(att.reason||''),140);
           const state=att.stage==='verified'?'这一次验证到单项反馈，不等于已经成片':noted||
                       (att.stage==='result'?'没有足够的可复现结果记录':'未记录这次尝试的处理结果');
           row.textContent=(steps?'尝试：'+steps+'。':'未记录动作细节。')+state+'。';
           list.append(row);
         }
         if(list.children.length)section.append(list);
       }
       const stored=g.rejectedSamples;
       if(pairs<2&&listedFrame(stored,slot,'before')&&listedFrame(stored,slot,'observed')){
         pairs++;void appendFailurePair(section,item.id,slot,stored);
       }else if(stored&&stored.status==='not_saved_disk_reserve'){
         section.append(proofLine('磁盘保护线触发，未保存这组对照图片。'));
       }
       body.append(section);
     }
     if(!shown)body.append(proofLine('没有已记录的静态入口或浏览器尝试。'));
     if(!pairs)body.append(proofLine('现有记录没有可核对的一对原生截图，不补画或猜测。'));
     body.append(link('查看完整原始判定','/diagnosis/'+item.id+'/trial.json'));
     loaded=true;
   }catch{
     const p=proofLine('这次没有可读取且能绑定任务的原始浏览器判定。仅保留任务阶段，不展示截图。');
     const retry=document.createElement('button');retry.type='button';retry.textContent='重试读取';
     retry.onclick=()=>{void reveal();};
      body.replaceChildren(head(),p,retry);
   }finally{
     pending=false;
   }
 }
 details.addEventListener('toggle',()=>{void reveal();});
 return details;
}
function checkedSourceBrief(item){
 const r=item?.automaticRecovery,s=r?.sourceBrief;
 if(!s||item.nativeCandidate||item.stagedCandidate||
    !['no-material','unavailable'].includes(r.editorial?.status)||r.authorPreview?.status==='candidate'||
    r.partialAction?.status==='candidate'||s.schema!=='studio/source-recovery-brief/v1'||!['failed','partial'].includes(item.status)||
    !FAILURE_DID.test(item.id||'')||s.diagnosis!==item.id||s.repo!==item.repo||
    !/^[A-Za-z0-9-]{1,100}\/[A-Za-z0-9_.-]{1,100}$/.test(s.repo||'')||s.repo.includes('..')||
    s.revision!==item.revision||!/^[a-f0-9]{40}$/.test(s.revision||'')||s.stage!==item.stage||
    s.reason!==item.reason||s.filmPass!==false||s.nativeResultVerified!==false||s.releaseApproved!==false||
    typeof s.previewOpened!=='boolean'||!Array.isArray(s.sources)||s.sources.length>12)return null;
 const root='https://github.com/'+s.repo, frozen=root+'/tree/'+s.revision;
 if(s.sourceUrl!==frozen)return null;
 const full=s.archiveCoverage==='verified-archive';
 if(full){
   if(s.archiveSha256!==item.archiveSha256||!/^[a-f0-9]{64}$/.test(s.archiveSha256||''))return null;
 }else if(!['pinned-source-only','archive-unverified'].includes(s.archiveCoverage)||
           s.archiveSha256!==null||s.sources.length||s.previewOpened)return null;
 const labels={'documentation':'项目文档','build-declaration':'构建或启动配置','page-candidate':'候选页面','license':'许可文本'};
 const seen=new Set(), links=[];
 for(const f of s.sources){
   if(!f||!Object.hasOwn(labels,f.kind)||typeof f.member!=='string'||f.member.length>160||seen.has(f.member))return null;
   const parts=f.member.split('/');
   if(parts.length>6||parts.some(p=>!(/^(?:[A-Za-z0-9][A-Za-z0-9_.-]{0,110}|\.github)$/).test(p)||p==='..'))return null;
   const href=root+'/blob/'+s.revision+'/'+parts.map(encodeURIComponent).join('/');
   if(f.url!==href||f.sha256!=null&&!/^[a-f0-9]{64}$/.test(f.sha256))return null;
   seen.add(f.member);links.push({name:labels[f.kind],member:f.member,href,sha:f.sha256||''});
 }
 return {s,links,full,frozen};
}
function sourceBriefDetails(item){
 const checked=checkedSourceBrief(item);
 if(!checked)return null;
 const {s,links,full,frozen}=checked;
 const box=document.createElement('details'), summary=document.createElement('summary');
 summary.textContent='文档摘要（未生成影片）';box.append(summary);
 const scope=full?'已核对同一提交的归档和下列公开文件。文件存在不等于能运行。':
   s.archiveCoverage==='pinned-source-only'?'已固定官方源码提交，尚未取得完整归档；没有检查项目文件。':
   '已固定官方源码提交；本机归档无法核验，没有引用其中的文件。';
 const observations=s.previewOpened?'这次浏览器已打开同一来源的页面；此摘要没有核验实机业务结果。':'此摘要没有已核验的实机业务结果。';
 const blocked='停在 '+(stageCN[s.stage]||s.stage)+'：'+explain(s.reason);
 const next=s.stage==='download'?'恢复会重新获取同一提交。':
   '可从本次判定核对缺项，再决定是否对同一提交恢复。';
 box.append(proofLine(scope),proofLine(observations),proofLine(blocked),proofLine(next));
 const external=(label,href)=>{const a=document.createElement('a');a.textContent=label;a.href=href;
   a.target='_blank';a.rel='noopener noreferrer';return a;};
 const take=external('查看固定提交源码',frozen);
 box.append(take);
 const list=document.createElement('ul');
 for(const f of links){
   const li=document.createElement('li');li.append(external(f.name+' · '+f.member,f.href));list.append(li);
 }
 if(links.length)box.append(list);
 const download=document.createElement('button');download.type='button';download.textContent='下载文字摘要';
 download.onclick=()=>{
   const text=['LaunchKit 固定源码摘要（未生成影片）',s.repo+' @ '+s.revision,frozen,scope,observations,blocked,next,
     ...links.map(f=>f.name+' · '+f.member+' · '+f.href+(f.sha?' · SHA-256 '+f.sha:''))].join('\n')+'\n';
   const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
   const a=document.createElement('a');a.href=url;a.download='launchkit-'+s.diagnosis+'-source.txt';a.click();
   setTimeout(()=>URL.revokeObjectURL(url),4000);
 };
 box.append(download);
 return box;
}
function automaticRecoveryDetails(row,item){
 const rec=item.automaticRecovery;
 if(!rec||rec.schema!=='studio/automatic-recovery/v1')return;
 const release=rec.authorPreview||{}, media=rec.editorial||{}, partial=rec.partialAction||{};
 if(partial.status==='candidate'&&partial.diagnosis===item.id&&/^[a-f0-9]{64}$/.test(partial.filmSha256||'')){
  const base='/diagnosis/'+item.id+'/partial-action/';
  const p=proofLine('单动作证据片：两张真实前后图，原生结果已独立复验；完整流程未验证。');
  p.append(document.createTextNode(' '),link('看已保留的结果',base+'film.mp4'),
           document.createTextNode(' · '),link('复核来源',base+'review.json'));
  row.append(p);
 }else if(partial.status==='checking'){
  row.append(proofLine('正在从已复验的单次动作中保留可核验结果。'));
 }
 if(release.status==='candidate'&&FAILURE_DID.test(release.diagnosis||'')&&/^[a-f0-9]{16}$/.test(release.nativeCandidate||'')){
  const p=proofLine('自动兜底：同一提交的作者发布包拍到了真实应用。源代码构建仍未通过。');
  p.append(document.createTextNode(' '),link('看作者发布包候选','/review-media/'+release.nativeCandidate+'/film.mp4'),
           document.createTextNode(' · '),link('看独立运行记录','/diagnosis/'+release.diagnosis+'/receipt.json'));
  row.append(p);
 }else if(release.status==='checking'){
  row.append(proofLine('自动兜底：正在查找同一提交的不可变作者发布包。'));
 }else if(release.status==='unavailable'){
  const p=proofLine('未能从同一提交的作者发布包获得可核验实机画面。');
  if(FAILURE_DID.test(release.diagnosis||''))p.append(document.createTextNode(' '),link('看独立尝试','/diagnosis/'+release.diagnosis+'/receipt.json'));
  row.append(p);
 }
 if(media.status==='candidate'&&media.diagnosis===item.id&&/^[a-f0-9]{64}$/.test(media.filmSha256||'')){
  const base='/diagnosis/'+item.id+'/documentary/';
  if(media.sourceCoverage==='selected-official-tree-materials-only'){
   if(!diagSelectedDocumentaryReady){
    row.append(proofLine('已生成本机资料片；当前工作台版本尚不能从这里播放。完整快照未取得，未运行项目。'));
    return;
   }
   row.append(proofLine('完整项目快照未取得；只核对固定提交里两张明确授权的资料图，未运行项目。'));
  }
  const p=proofLine('备用资料片：来自这个提交的授权界面截图，静音，未验证真实操作。');
  p.append(document.createTextNode(' '), link('观看资料片',base+'film.mp4'),document.createTextNode(' · '),link('查看出处、署名和授权',base+'review.json'));
  row.append(p);
 }else if(media.status==='material'&&media.diagnosis===item.id&&media.nativeResultVerified===false&&
           media.publicationReviewRequired===true&&/^[a-f0-9]{64}$/.test(media.posterSha256||'')){
  const base='/diagnosis/'+item.id+'/material/';
  const p=proofLine('已保存一张有明确授权的项目截图与来源。它只是备选素材，不是影片或实机验证。');
  if(diagMaterialReady){
   p.append(document.createTextNode(' '),link('查看授权截图',base+'poster.jpg'),
            document.createTextNode(' · '),link('查看来源与署名',base+'review.json'));
  }else{
   p.append(document.createTextNode(' 当前运行版本尚不能从页面打开这张图。'));
  }
  row.append(p);
 }else if(media.status==='preserving-material'){
  row.append(proofLine('正在保存可复核的授权截图与来源。'));
 }else if(media.status==='no-material'||media.status==='unavailable'){
  const count=Number.isSafeInteger(media.acceptedCount)?media.acceptedCount:null;
  const withheld=Number.isSafeInteger(media.withheldUnclearScope)&&media.withheldUnclearScope>0?'另有 '+media.withheldUnclearScope+' 张潜在界面图因授权范围不明未采用。':'';
  row.append(proofLine(media.status==='no-material'?
    '自动找素材：'+(count===1?'找到 1 张合格界面图，不足以剪资料片。':'没有足够可确认授权的界面图。')+withheld:
    '已自动尝试素材兜底，但没有产出通过编码复核的资料片。'));
 }else if(media.status==='checking'||media.status==='rendering'){
  row.append(proofLine(media.status==='rendering'?'正在剪辑静音资料片。':'正在扫描此提交中的授权项目界面图。'));
 }
 const sourceSummary=sourceBriefDetails(item);
 if(sourceSummary)row.append(sourceSummary);
}
function renderDiagnosisCard(item,host){
 const row=document.createElement('div');row.className='row';
 const title=document.createElement('p');
 title.textContent=(item.recoveryMode==='author-browser-release'?'[作者发布包恢复] ':isFixtureDiagnosis(item)?'[合成回归] ':item.recoveryMode==='operator-selected-entry'?'[用户指定入口 · 非首跑] ':'')+
   item.repo+' · '+(item.revision||'未锁定').slice(0,10)+' · '+diagnosisLabel(item);
 row.append(title);
  const pin=sourceBranchLabel(item),revision=typeof item.revision==='string'&&/^[a-f0-9]{40}$/.test(item.revision)?item.revision:'';
  if(pin||revision)row.append(proofLine([pin,revision&&'固定提交：'+revision].filter(Boolean).join(' · ')));
 if(item.projectCard&&item.projectCard.title)row.append(researchCard(item));
 const text=document.createElement('small');text.textContent=explain(item.reason)+' ';row.append(text);
  row.append(link('查看判定记录','/diagnosis/'+item.id+'/receipt.json'));
  if(item.briefAvailable===true&&hasArchive(item))row.append(document.createTextNode(' · '),
             link('产品研究','/diagnosis/'+item.id+'/brief.json'));
 if(item.recoveryMode==='author-browser-release'&&item.parent&&FAILURE_DID.test(item.parent))row.append(document.createTextNode(' · '),link('查看原源码记录','/diagnosis/'+item.parent+'/receipt.json'));
 if(item.capturedSteps)row.append(document.createTextNode(' · '),link('连续动作证据','/diagnosis/'+item.id+'/narrative.json'));
 if(item.stagedCandidate&&!item.nativeCandidate)row.append(document.createTextNode(' · '),
       link('播放暂存母版（未归档）','/staged-media/'+item.stagedCandidate+'/film.mp4'));
 if(item.nativeCandidate)row.append(document.createTextNode(' · '),
       link(item.status==='author_candidate'?'查看作者发布包实拍候选':'查看本次成片','/review-media/'+item.nativeCandidate+'/film.mp4'),document.createTextNode(' · '),
       link('成片证据','/review-media/'+item.nativeCandidate+'/review.json'));
   const direct=['failed','partial'].includes(item.status)?recoverySummary(item):'';
   const health=previewSummary(item);
   if(health)row.append(proofLine(health));
   if(!health||item.previewHealth?.schema!=='studio/ready-preview/v2')
    for(const line of observedPreviewSummaries(item))row.append(proofLine(line));
   const runtime=item.runtimeEvidence;
   if(runtime?.reason==='verified_isolated_runner_unavailable')
    row.append(proofLine('找到了构建或启动线索；当前没有经验证的全栈隔离运行环境，未执行仓库的安装、构建或后端启动。'));
   automaticRecoveryDetails(row,item);
   if(direct)row.append(proofLine(direct));
 if(item.status==='awaiting_checkpoint')row.append(proofLine('本次启动没有检测到这项任务在运行。为避免重复执行，距最近记录未满 13 分钟时不能恢复。'));
 if(item.status==='interrupted')row.append(proofLine('已写入的素材和证据仍可查看。打开下方的恢复选项，系统会尝试复用已核验的阶段；未保存的过程不会从原秒数续跑。'));
 if(item.singleActionVerified)row.append(document.createTextNode(' · '),link('原始重放记录','/diagnosis/'+item.id+'/trial.json'));
 const details=failureDisclosure(item);if(details)row.append(details);
 if(!['working','awaiting_checkpoint'].includes(item.status)&&!isFixtureDiagnosis(item))addFootageTools(row,item);
 host.append(row);
}

function diagnosisSearch(host){
 let input=document.getElementById('diagHistorySearch');
 if(!input){
  const wrap=document.createElement('div'),label=document.createElement('label');
  input=document.createElement('input');input.id='diagHistorySearch';input.type='search';
  input.autocomplete='off';input.maxLength=110;input.placeholder='仓库名 / 分支 / 提交 SHA / 任务 ID';
  label.htmlFor=input.id;label.textContent='找本机任务';
  input.addEventListener('input',()=>{diagnosisQuery=input.value;renderDiagnosisHistory()});
  wrap.className='copy';wrap.append(label,input);
  host.before(wrap);
 }
}
function renderDiagnosisHistory(){
 const host=el('diagHistory');
 diagnosisSearch(host);
 const key=(diagnosisQuery||'').trim().toLowerCase();
 const match=item=>!key||[item.repo,item.sourceBranch,item.requestedBranch,item.id,item.revision,item.reason].some(v=>typeof v==='string'&&v.toLowerCase().includes(key));
 const ordinary=diagnosisHistory.filter(item=>!isFixtureDiagnosis(item)&&match(item));
 const live=ordinary.slice(0,key?12:6);
 const fixtures=diagnosisHistory.filter(item=>isFixtureDiagnosis(item)&&match(item)).slice(0,6);
 const displayed=showFixtureHistory?[...live,...fixtures]:live;
 const ids=new Set(displayed.map(item=>item.id));
 for(const id of failureDetails.keys())if(!ids.has(id))failureDetails.delete(id);
 host.replaceChildren();
 if(!live.length)host.append(proofLine(key?'没有匹配的公开仓任务。':'还没有 GitHub 任务。'));
 if(!key&&ordinary.length>live.length)host.append(proofLine('显示最近 '+live.length+' 项。可按仓库、固定提交或任务 ID 找更早的记录。'));
 for(const item of live)renderDiagnosisCard(item,host);
 if(fixtures.length){
   const b=document.createElement('button');b.type='button';
   b.textContent=showFixtureHistory?'隐藏合成回归':'显示合成回归';
   b.setAttribute('aria-pressed',String(showFixtureHistory));
   b.onclick=()=>{showFixtureHistory=!showFixtureHistory;renderDiagnosisHistory();};
   host.append(b);
   if(showFixtureHistory){
     const section=document.createElement('section'),h=document.createElement('h3');
     h.textContent='合成回归（不计入真实产品任务）';section.append(h);
     for(const item of fixtures)renderDiagnosisCard(item,section);
     host.append(section);
   }
 }
}

let diagTimer,lastScreened='',diagSeen=false,githubBranchReady=false,diagMaterialReady=false,diagSelectedDocumentaryReady=false;
function sourceBranchLabel(item){
 const branch=typeof item?.sourceBranch==='string'?shortText(item.sourceBranch,120):'';
 const requested=typeof item?.requestedBranch==='string'?shortText(item.requestedBranch,120):'';
 return branch?(item.sourceRefKind==='default'?'默认分支：':'指定分支：')+branch:requested?'请求分支（未锁定）：'+requested:'';
}
function setBranchCapability(enabled){
 githubBranchReady=enabled===true;
 const holder=el('branchSelection'),field=el('repoBranch');
 if(holder)holder.hidden=!githubBranchReady;
 if(field)field.disabled=!githubBranchReady;
}
function diagnosisRequest(){
 const url=el('repoUrl').value.trim(), branch=el('repoBranch')?.value.trim()||'';
 const tree=/^(?:https:\/\/github\.com\/)?[^/]+\/[^/]+\/tree\/(.+?)\/?$/.exec(url);
 if(!githubBranchReady&&(branch||tree&&!/^[a-fA-F0-9]{40}$/.test(tree[1])))
   throw Error('现有服务还未加载分支选择；此处可用仓库首页或完整提交链接。');
 return branch?{url,branch}:{url};
}
el('jobHistoryJump').addEventListener('click',()=>{el('jobHistory').open=true});
async function pollDiag(){try{const ans=await fetch('/api/diagnosis/status',{cache:'no-store'});if(!ans.ok)throw Error('读取失败');const s=await ans.json();
 setBranchCapability(s.features?.githubBranchSelection===true);
 diagMaterialReady=s.features?.editorialMaterialStill===true;
 diagSelectedDocumentaryReady=s.features?.selectedDocumentary===true;
  const c=s.task.current;el('diagnose').disabled=!!s.task.busy;
  const recovery=automaticProgress(c);
  const progressing=['working','queued','running'].includes(c?.status);
  const outcome=recovery||(s.task.busy&&progressing?'正在'+(stageCN[c.stage]||c.stage):c&&diagnosisLabel(c));
  el('diagLive').textContent=c&&(!isFixtureDiagnosis(c)||showFixtureHistory)?
    outcome+' · '+c.repo+(sourceBranchLabel(c)?' · '+sourceBranchLabel(c):'')+
    (c.revision?' · '+c.revision:'')+(!recovery&&c.reason?' · '+explain(c.reason):''):'';
diagnosisHistory=Array.isArray(s.history)?s.history.filter(x=>x&&typeof x.repo==='string'&&FAILURE_DID.test(x.id)):[];
el('jobHistoryJump').hidden=!diagnosisHistory.length;
if(c&&(c.status==='candidate'||c.status==='staged')&&!s.task.busy){
 const boundary=c.id+':'+c.status;
 if(boundary!==lastScreened){lastScreened=boundary;if(diagSeen)refresh(false)}
}
diagSeen=true;
renderDiagnosisHistory();
clearTimeout(diagTimer);
if(s.task.busy||diagnosisHistory.some(x=>x.status==='awaiting_checkpoint'))diagTimer=setTimeout(pollDiag,s.task.busy?1300:15000);
}catch(e){el('diagLive').textContent=e.message;}}
el('diagForm').onsubmit=async e=>{e.preventDefault();el('diagnose').disabled=true;el('diagLive').textContent='正在校验链接';try{const r=await fetch('/api/diagnosis',{method:'POST',headers:{'content-type':'application/json','x-session':document.querySelector('meta[name=session]').content},body:JSON.stringify(diagnosisRequest())});const b=await r.json();if(!r.ok)throw Error(explain(b.error));const f=el('initialClip').files[0];if(f){try{const saved=await sendClip(b.id,f,el('initialRole').value);el('uploadLive').textContent='已保存用户录屏（'+saved.duration+' 秒），不会当作自动证明。';el('initialClip').value=''}catch(x){el('uploadLive').textContent='录屏未保存：'+x.message+'。主任务仍继续。'}}await pollDiag()}catch(err){el('diagLive').textContent='未开始：'+err.message;el('diagnose').disabled=false}};pollDiag();
