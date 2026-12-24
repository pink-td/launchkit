/* DOM + poll contract only; no installed DOM, browser, filesystem writes, or network. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const test=require('node:test');
const source=fs.readFileSync(path.resolve(__dirname,'../frontend/reel-ui.js'),'utf8');
new vm.Script(source,{filename:'reel-ui.js'});
function section(start,end){
 const a=source.indexOf(start),b=source.indexOf(end,a+start.length);
 assert.ok(a>=0&&b>a,start);return source.slice(a,b);
}
class Node{
 constructor(tag){this.tag=tag;this.nodes=[];this.value='';this._text='';}
 append(...other){this.nodes.push(...other);}
 replaceChildren(...other){this.nodes=other;}
 addEventListener(){}
 setAttribute(k,v){this[k]=v;}
 get textContent(){return this._text+this.nodes.map(q=>q.textContent).join('');}
 set textContent(text){this._text=String(text);this.nodes=[];}
}
const element=id=>fields[id]||=(new Node(id)),fields={};
const document={createElement:t=>new Node(t),createTextNode:t=>{const v=new Node('#text');v.textContent=t;return v;}};
let state;
const ctx=vm.createContext({document,fetch:async(route)=>{
 assert.equal(route,'/api/diagnosis/status');return {ok:true,json:async()=>state};
},clearTimeout(){},setTimeout(){},el:element,token(){return 'fake';},stageCN:{pin:'锁定提交',startup:'启动',build:'源码构建'},
 isFixtureDiagnosis:()=>false,showFixtureHistory:false,
 explain:x=>x||'',researchCard:()=>new Node('research'),failureDisclosure:()=>null,
 recoveryEntries(){},setBranchCapability(){},sourceBranchLabel(){return '';},
 renderDiagnosisHistory(){},refresh(){},diagSeen:false,lastScreened:'',diagnosisHistory:[],diagTimer:null,diagMaterialReady:false,diagSelectedDocumentaryReady:false,
 link:(text,href)=>{assert.match(href,/^\/(?!\/)/);const n=new Node('a');n.textContent=text;n.href=href;return n;}});
const body=[
 section('function addFootageTools(','function exactDiagnosis('),
 section('function diagnosisLabel(','function attemptSteps('),
 section('function checkedSourceBrief(','function diagnosisSearch('),
 section('async function pollDiag(){',"el('diagForm').onsubmit"),
].join('\n');
vm.runInContext(body,ctx);
const sha='b'.repeat(64),rev='a'.repeat(40),did='diag-'+'e'.repeat(18);
const base={id:did,repo:'fixture/project',revision:rev,archiveSha256:sha,sourceClass:'public-github',
 stage:'build',status:'failed',reason:'missing_manifest'};
const rec={schema:'studio/automatic-recovery/v1',authorPreview:{status:'not-eligible'},editorial:{status:'not-started'}};
const h={schema:'studio/ready-preview/v2',entry:'dist/index.html',httpStatus:200,visibleWorkspace:true,
 backendVerified:false,archiveSha256:sha,adapter:'isolated-static-browser',exactArchiveDocument:true,
 sameOriginDocument:true,safeDocumentChecks:true,documentStamp:'c'.repeat(24)};
const seen={schema:'studio/observed-preview/v1',archiveSha256:sha,backendVerified:false,entries:[
 {entry:'docs/help.html',visibleNodes:3,eligiblePlans:0},{entry:'https://example.invalid/hidden',visibleNodes:2,eligiblePlans:0}
]};
function card(item){const host=new Node('host');ctx.renderDiagnosisCard(item,host);return host;}
function all(node,test){return (test(node)?[node]:[]).concat(node.nodes.flatMap(c=>all(c,test)));}

test('pin/download neither request a recording nor advertise an unavailable brief',()=>{
 let n=card({...base,stage:'pin',revision:null,archiveSha256:null,briefAvailable:false});
 assert.match(n.textContent,/未能锁定公开提交.*没有下载.*没有启动应用/);
 assert.doesNotMatch(n.textContent,/录屏|产品研究/);
 assert.equal(all(n,x=>x.tag==='input').length,0);
 n=card({...base,stage:'download',archiveSha256:null,briefAvailable:false});
 assert.match(n.textContent,/提交已固定.*没有启动应用/);
 assert.doesNotMatch(n.textContent,/录屏|产品研究/);
 assert.match(n.textContent,/填写同一提交的链接/);
});

test('automatic build recovery does not ask for assets or offer the same step twice',()=>{
 const n=card({...base,briefAvailable:true,recovery:{missing:'旧句',action:'可提供预构建的公开版本或补充本地产品录屏'},
   automaticRecovery:{...rec,authorPreview:{status:'checking'}}});
 assert.match(n.textContent,/正在查找同一提交的不可变作者发布包/);
 assert.equal(all(n,x=>x.tag==='input').length,0);
 assert.doesNotMatch(n.textContent,/可提供预构建|补充本地产品录屏|试同提交的作者浏览器发布包/);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('/brief.json')).length,1);
});

test('history distinguishes old navigation, observed-only, and verified v2',()=>{
 const n=card({...base,stage:'action',previewHealth:{...h,schema:'studio/ready-preview/v1',entry:'data/tos.example.html'},observedPreviews:seen});
 assert.match(n.textContent,/历史记录曾打开页面：data\/tos.example.html.*未核定/);
 assert.match(n.textContent,/浏览器探测打开：docs\/help.html.*未验证产品动作或后端/);
 assert.match(n.textContent,/\u64cd\u4f5c\u8d44\u683c\u68c0\u67e5/);
 assert.doesNotMatch(n.textContent,/example.invalid|已验证同一归档/);
 const ready={...base,stage:'capture',singleActionVerified:true,previewHealth:h};
 assert.match(card(ready).textContent,/已验证同一归档的隔离浏览器入口：dist\/index.html.*未运行后端/);
 for(const bad of [{...h,archiveSha256:'f'.repeat(64)},{...h,exactArchiveDocument:false},{...h,entry:'../../secret'},{...h,backendVerified:true}]){
  assert.doesNotMatch(card({...ready,previewHealth:bad}).textContent,/已验证同一归档/);
 }
 assert.doesNotMatch(card({...ready,selectedEntry:'other.html'}).textContent,/已验证同一归档/);
});

test('one authorized view opens only a still and its rights receipt after the endpoint is ready',async()=>{
 const material={status:'material',diagnosis:base.id,posterSha256:'a'.repeat(64),
     nativeResultVerified:false,publicationReviewRequired:true};
 const item={...base,automaticRecovery:{...rec,editorial:material}};
 state={features:{},history:[item],task:{busy:false,current:item}};await ctx.pollDiag();
 const old=card(item);
 assert.match(old.textContent,/尚不能从页面打开/);
 assert.equal(all(old,x=>x.tag==='a'&&x.href.includes('/material/')).length,0);
 state.features.editorialMaterialStill=true;await ctx.pollDiag();
 const n=card(item);
 assert.match(n.textContent,/不是影片或实机验证/);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('/material/poster.jpg')).length,1);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('/material/review.json')).length,1);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('.mp4')).length,0);
 const unrelated=card({...base,automaticRecovery:{...rec,editorial:{...material,diagnosis:'diag-'+'9'.repeat(18)}}});
 assert.equal(all(unrelated,x=>x.tag==='a'&&x.href.includes('/material/')).length,0);
});

test('a partial official source announces disclosure and binds playback to route capability',async()=>{
 const material={status:'candidate',diagnosis:base.id,filmSha256:sha,
  sourceCoverage:'selected-official-tree-materials-only',sourceArchiveAcquired:false};
 const item={...base,stage:'download',archiveSha256:null,automaticRecovery:{...rec,editorial:material}};
 state={features:{},history:[item],task:{busy:false,current:item}};await ctx.pollDiag();
 let n=card(item);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.includes('/documentary/')).length,0);
 assert.match(n.textContent,/\u672a\u8fd0\u884c\u9879\u76ee/);
 state.features.selectedDocumentary=true;await ctx.pollDiag();
 n=card(item);
 assert.match(n.textContent,/\u5b8c\u6574\u9879\u76ee\u5feb\u7167\u672a\u53d6\u5f97/);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('/documentary/film.mp4')).length,1);
 assert.equal(all(n,x=>x.tag==='a'&&x.href.endsWith('/documentary/review.json')).length,1);
 assert.equal(item.status,'failed');
});

test('source-only details require the exact failed task and only canonical GitHub links',()=>{
 const frozen='https://github.com/'+base.repo+'/tree/'+rev;
 const readme={kind:'documentation',member:'README.md',url:'https://github.com/'+base.repo+'/blob/'+rev+'/README.md',sha256:'d'.repeat(64)};
 const brief={schema:'studio/source-recovery-brief/v1',repo:base.repo,diagnosis:did,revision:rev,stage:base.stage,reason:base.reason,
   sourceUrl:frozen,archiveCoverage:'verified-archive',archiveSha256:sha,previewOpened:false,
   nativeResultVerified:false,filmPass:false,releaseApproved:false,sources:[readme]};
 const withBrief=(s=brief,p={})=>({...base,...p,automaticRecovery:{...rec,editorial:{status:'no-material'},sourceBrief:s}});
 let n=card(withBrief());
 assert.match(n.textContent,/\u6587\u6863\u6458\u8981.*\u672a\u751f\u6210\u5f71\u7247/);
 assert.equal(all(n,x=>x.href===frozen).length,1);
 assert.equal(all(n,x=>x.href===readme.url&&x.rel==='noopener noreferrer').length,1);
 assert.equal(all(n,x=>x.href?.endsWith('.mp4')).length,0);
 assert.equal(all(n,x=>x.tag==='button'&&x.textContent==='\u4e0b\u8f7d\u6587\u5b57\u6458\u8981').length,1);
 for(const bad of [{diagnosis:'diag-'+'1'.repeat(18)},{revision:'2'.repeat(40)},{archiveSha256:'5'.repeat(64)},
   {sourceUrl:'javascript:alert(1)'},{filmPass:true},{stage:'startup'},{sources:[{...readme,url:'https://elsewhere.invalid'}]},
   {sources:[{...readme,member:'../../etc/passwd'}]}]){
  n=card(withBrief({...brief,...bad}));assert.equal(all(n,x=>x.href?.startsWith('https://github.com')).length,0);
 }
 n=card(withBrief({...brief,stage:'download',archiveCoverage:'pinned-source-only',archiveSha256:null,sources:[]},
                  {stage:'download',archiveSha256:null}));
 assert.equal(all(n,x=>x.href===frozen).length,1);
 assert.equal(all(n,x=>x.href===readme.url).length,0);
});

test('primary status stays failed while fallback is checked or runs out of material',async()=>{
 const c={...base,automaticRecovery:{...rec,editorial:{status:'checking'}}};
 state={features:{},history:[],task:{busy:true,current:c}};await ctx.pollDiag();
 assert.match(fields.diagLive.textContent,/主流程未通过.*正在.*找授权界面素材/);
 c.automaticRecovery.editorial.status='no-material';state.task.busy=false;await ctx.pollDiag();
 assert.match(fields.diagLive.textContent,/主流程未通过.*未找到足够授权素材/);
 assert.equal(c.status,'failed');
});
