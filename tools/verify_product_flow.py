"""Exercise the ordinary HTTP endpoint in-process. Only Official-GitHub acquisition
is replaced by a local, labelled fixture; from the ZIP on, capture/encode/QA are real.
No network, zero paid models. This does not count as a GitHub holdout."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import hashlib,json,re,time,secrets,zipfile
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import api,github_trial
from backend.core import DATA
from backend.evidence_reel import secure,sha
from fastapi.responses import JSONResponse

def run(kind='text',capture_only=False):
    rev='b81b73229f23a0fc687f929e4f8aa8544c6cad21';repo='example-lab/amount-study'
    html="""<!doctype html><meta charset=utf-8><title>Amount Study</title><meta name=description content="Explore how a starting amount changes when a multiplier is applied.">
<style>body{background:#f8f7f1;color:#163433;font:28px Segoe UI;margin:0}main{max-width:860px;margin:80px auto;padding:36px;border-top:6px solid #198d83}small{color:#537a72}h1{font:600 66px Segoe UI;margin:10px 0}button{font:inherit;border:0;border-radius:7px;padding:11px 20px;margin-right:12px;color:white;background:#226b60}.value{margin:32px 0;font:600 65px Segoe UI}</style>
<main><small>MEASUREMENTS</small><h1>Amount Study</h1><p>A starting amount. Two observable outcomes.</p>
<button id=a type=button>Calculate total</button><button id=b type=button hidden>Apply multiplier</button><div class=value id=out>0 units</div></main>
<script>let x=0;a.onclick=()=>{x=21*4;out.textContent=x+' units';b.hidden=false};b.onclick=()=>{if(x){x=x*2;out.textContent=x+' units'}}</script>"""
    if kind=='graphic':
        rev='ded750e9da87d72deb90161ba6d5eb38fa753a13';repo='example-lab/mosaic-study'
        html="""<!doctype html><meta charset=utf-8><title>Mosaic Study</title><meta name=description content="Compare native geometry layouts on a shared design board.">
<style>body{font:24px Segoe UI;background:#f0efe9;color:#203737}main{max-width:1000px;margin:54px auto}h1{font-size:48px}button{font:inherit;padding:10px 16px;background:#225c57;color:white;border:0;border-radius:6px;margin-right:12px}svg{display:block;margin:26px 0;background:#e0e5da;border:2px solid #667968;border-radius:9px}</style>
<main><h1>Mosaic Study</h1><p>Preview the geometry before and after each proportion change.</p><button id=change type=button>Calculate proportions</button><button id=extend type=button hidden>Apply variation</button>
<svg id=preview aria-label="Tile arrangement" width=940 height=380 viewBox="0 0 940 380"><rect id=tile x=120 y=68 width=135 height=215 rx=6 fill="#385e72"></rect><path id=outline d="M 95 326 L 295 326 L 295 310" fill="none" stroke="#5f6852" stroke-width=4></path></svg></main>
<script>const ns="http://www.w3.org/2000/svg";function piece(id,x,w,fill){let r=document.createElementNS(ns,'rect');for(let [k,v] of Object.entries({id,x,y:68,width:w,height:215,rx:6,fill}))r.setAttribute(k,v);preview.append(r)}change.onclick=()=>{tile.setAttribute('width','235');piece('middle',390,140,'#b66842');extend.hidden=false};extend.onclick=()=>{document.querySelector('#middle').setAttribute('width','235');piece('right',700,160,'#73884d')}</script>"""
    if kind=='ledger':
        rev='7aea16d9737992638c13e74b65aea4012b6ba1e5';repo='example-lab/work-ledger'
        html="""<!doctype html><meta charset=utf-8><title>Work Ledger</title><meta name=description content="Track a small work queue, keep a new item, and confirm completed entries.">
<style>body{font:24px Segoe UI;background:#eeeade;color:#25393e}main{max-width:900px;margin:55px auto}h1{font-size:55px}input[type=text]{font:inherit;width:620px;padding:12px}ul{background:#fffdf5;border:1px solid #56716b;padding:8px 22px;list-style:none}li{padding:14px 8px;border-bottom:1px solid #c5cbbe;display:flex;gap:16px}li strong{min-width:260px}li span{color:#547467}li.done{background:#2b5d53;color:#fff}li.done span{color:#dcebe2}input[type=checkbox]{width:24px;height:24px}</style>
<main><h1>Work Ledger</h1><label>Add a work item, press Enter <input id=title type=text></label><ul id=queue aria-label="Work items"></ul></main>
<script>const key='studio-synthetic-queue';let items=JSON.parse(localStorage.getItem(key)||'null')||[['Amber review',false],['Birch sample',false]];function draw(){queue.replaceChildren();items.forEach(([name,on],i)=>{let li=document.createElement('li');li.id='row'+i;li.className=on?'done':'';let check=document.createElement('input');check.type='checkbox';check.checked=on;check.setAttribute('aria-label','Mark '+name);let strong=document.createElement('strong'),status=document.createElement('span');strong.textContent=name;status.textContent=on?'Complete':'In progress';li.append(check,strong,status);queue.append(li);check.onchange=()=>{items[i][1]=check.checked;localStorage.setItem(key,JSON.stringify(items));draw()}})}draw();title.onkeydown=e=>{if(e.key==='Enter'&&title.value.trim()){items.push([title.value.trim(),false]);localStorage.setItem(key,JSON.stringify(items));title.value='';draw()}}</script>"""
    extra={}
    entry_name='index.html'
    if kind=='entrytriage':
        rev='e05f5a5e51cc1b2da6bd83c93b44ac77e33ea11c';repo='example-lab/workshop-triage'
        entry_name='dist/index.html'
        extra.update({'index.html':'<html><body>{% csrf_token %}<button>Wrong target</button></body></html>',
                      'misc/prototype-editor/index.html':'<button>Change theme</button>',
                      'src/templates/panel.html':'<div><button>Apply</button></div>',
                      'package.json':'{"scripts":{"build":"unused test declaration"}}','package-lock.json':'{}',
                      'tests/e2e/workshop.spec.ts':"test('calculate and apply', async ({ page }) => { await page.getByRole('button', {name:'Calculate total'}).click(); await page.getByRole('button', {name:'Apply multiplier'}).click(); });"})
    if kind=='wrong-entry-after-action':
        assert capture_only, 'Entry identity checks must not render or publish.'
        repo='example-lab/'+kind;rev=hashlib.sha256(kind.encode('ascii')).hexdigest()[:40]
        mark='x=21*4;'
        assert html.count(mark)==1
        html=html.replace(mark,'history.replaceState(null,"","/placeholder.html");'+mark)
    if kind=='ink':
        repo='example-lab/local-drawing';rev='7c2c4a8d631cdf37c8fdf864c7b6d1a593ccf05b'
        html='''<!doctype html><meta charset=utf-8><title>Draftboard</title>
<meta name=description content="Draw and compare visible brush strokes on a local drawing canvas.">
<style>body{margin:0;background:#e5e9dd;color:#234f41;font:22px Segoe UI}main{max-width:1050px;margin:58px auto}h1{font:650 68px Segoe UI;margin:5px 0}.tool{font:22px Segoe UI;background:#1b5546;color:#eee;padding:8px 18px;border:none;margin-bottom:15px}canvas{display:block;background:#fffdf2;border:2px solid #486256;cursor:crosshair;touch-action:none}</style>
<main><h1>Drawing Studio</h1><p>Draw with the mouse on the canvas and compare your marks.</p><button class=tool type=button aria-pressed=true>Brush</button><canvas id=paint aria-label="Drawing canvas" width=960 height=520></canvas></main>
<script>const board=document.getElementById("paint"), brush=board.getContext("2d");let active=false,last=null;
brush.lineWidth=15;brush.lineCap="round";brush.lineJoin="round";brush.strokeStyle="#165244";
const where=e=>[e.offsetX,e.offsetY];
board.addEventListener("pointerdown",e=>{active=true;last=where(e)});
board.addEventListener("pointermove",e=>{if(!active||!e.buttons)return;const next=where(e);brush.beginPath();brush.moveTo(...last);brush.lineTo(...next);brush.stroke();last=next;});
for(const name of ["pointerup","pointerleave","pointercancel"])board.addEventListener(name,()=>{active=false;last=null});</script>'''
    if kind in ('datafile','same-entry-hash','nested-module-workspace','nested-module-missing'):
        repo='example-lab/grid-study';rev='9ab3189459079d15dbacd712bc0eaa9a18129bc3'
        html="""<!doctype html><meta charset=utf-8><title>Grid Study</title><meta name=description content="Explore local tabular data, then order the same records by their measured values.">
<style>body{font:22px Segoe UI;background:#edf2ed;color:#193c37}main{max-width:860px;margin:60px auto}h1{font-size:50px}input,button{font:inherit;margin:10px 14px 10px 0}table{margin:15px 0;border-collapse:collapse;font-size:30px;width:100%;background:#fdfdf6}td,th{padding:8px 12px;text-align:left;border-bottom:2px solid #9faea5}</style>
<main><h1>Grid Study</h1><p>Explore a local table without uploading data.</p><label>Open local CSV <input id=src type=file accept=".csv,text/csv"></label><button id=sorter type=button hidden>Sort by units</button><table id=grid aria-label="Data table"><thead><tr><th>Category</th><th>Units</th><th>Region</th></tr></thead><tbody id=body></tbody></table></main>
<script>const input=document.getElementById('src'),list=document.querySelector('#grid tbody'),sorter=document.getElementById('sorter');let rows=[];function draw(){list.replaceChildren();for(const cells of rows){const tr=document.createElement('tr');tr.id='record'+cells[0];for(const v of cells){let td=document.createElement('td');td.textContent=v;tr.append(td)}list.append(tr)}}input.onchange=async()=>{let raw=await input.files[0].text();rows=raw.trim().split(String.fromCharCode(10)).slice(1).map(s=>s.split(','));draw();sorter.hidden=false};sorter.onclick=()=>{rows.sort((l,r)=>Number(r[1])-Number(l[1]));draw()}</script>"""
    if kind in ('nested-module-workspace','nested-module-missing'):
        assert capture_only, 'Nested-module fixtures must not render or publish.'
        repo='example-lab/'+kind;rev=hashlib.sha256(kind.encode('ascii')).hexdigest()[:40]
        entry_name='dist/index.html'
        markup,old_script=html.split('<script>',1)
        live=old_script.rsplit('</script>',1)[0]
        change='rows.sort((l,r)=>Number(r[1])-Number(l[1]));'
        assert live.count(change)==1
        extra['dist/assets/grid.mjs']='import { byUnits } from "fixed-grid-order";'+live.replace(change,'rows.sort(byUnits);')
        extra['dist/assets/marker.mjs']='export const relativeModuleFixture=true;'
        # A top-level homonym must not satisfy the nested import-map reference.
        extra['lib/order.mjs']='export const byUnits=()=>{throw new Error("wrong archive root");};'
        if kind=='nested-module-workspace':
            extra['dist/lib/order.mjs']='export const byUnits=(l,r)=>Number(r[1])-Number(l[1]);'
        html=markup+'''<script type="importmap">{"imports":{"fixed-grid-order":"./lib/order.mjs"}}</script>
<script type="module">import { relativeModuleFixture } from "./assets/marker.mjs"; if (!relativeModuleFixture) { document.body.textContent="Module unavailable"; }</script>
<script type="module" src="assets/grid.mjs"></script>'''
    if kind=='same-entry-hash':
        assert capture_only, 'Entry identity checks must not render or publish.'
        repo='example-lab/'+kind;rev=hashlib.sha256(kind.encode('ascii')).hexdigest()[:40]
        mark="let raw=await input.files[0].text();"
        assert html.count(mark)==1
        html=html.replace(mark,mark+'history.replaceState(null,"","#result");')
    if kind=='nativefields':
        repo='example-lab/batch-yield';rev='783f729581ddd65843f707259a7ed7391fb47ac7'
        html="""<!doctype html><meta charset=utf-8><title>Batch yield</title><meta name=description content="Compare how the verified yield changes when the measured quantity changes.">
<style>body{background:#e7eee8;color:#16372f;font:26px Segoe UI;margin:0}main{max-width:920px;margin:90px auto;padding:38px;background:#f9faf2}h1{font:600 62px Segoe UI}section{display:flex;gap:34px}label{flex:1}input{display:block;box-sizing:border-box;width:100%;font:500 48px Segoe UI;background:#fffef9;color:#193c36;padding:17px;border:2px solid #78988d}</style>
<main><h1>Batch yield</h1><p>Compare the yield of two measured quantities.</p><section><label>Quantity<input id=q type=text></label><label>Projected yield<input id=result type=text readonly></label></section></main>
<script>const qty=document.querySelector('#q'),yieldBox=document.querySelector('#result');qty.addEventListener('input',()=>{let n=Number(qty.value);yieldBox.value=qty.value.trim()&&Number.isFinite(n)?String(6+3*n):''})</script>"""
    if kind=='typescript':
        repo='example-lab/amount-typescript';rev='b6eabbf3068d9253a0768fa441e713303c1c80ae'
        left=html.split('<script>')[0]
        html=left+'<script type="module" src="./main.ts"></script>'
        extra['main.ts']='import { scale } from "./units.ts"; const a=document.querySelector<HTMLButtonElement>("#a")!; const b=document.querySelector<HTMLButtonElement>("#b")!; const out=document.querySelector<HTMLElement>("#out")!; let n:number=0; a.onclick=()=>{n=scale(21,4);out.textContent=n+" units";b.hidden=false}; b.onclick=()=>{n=scale(n,2);out.textContent=n+" units"};'
        extra['units.ts']='export function scale(x:number,by:number):number{return x*by;}'
    if kind in ('react','react18','reactdep'):
        repo='example-lab/react-quantity';rev='8157cf0db1af7897654c938e24377f6e2c600999'
        html='<html lang="en"><meta charset="utf-8"><title>Quantity Desk</title><div id="root"></div><script type="module" src="/src/main.tsx"></script></html>'
        extra['package.json']='{"dependencies":{"react":"19.2.4","react-dom":"19.2.4"}}'
        extra['src/main.tsx']='import {createRoot} from "react-dom/client";import {Desk} from "./Desk";import "./style.css";createRoot(document.getElementById("root")!).render(<Desk/>);'
        extra['src/Desk.tsx']='import {useState} from "react";export function Desk(){const [q,setQ]=useState("");return <main><p>PRODUCTION PLANNING</p><h1>Quantity desk</h1><h2>Plan the output of a batch</h2><section><label>Quantity<input id="qty" type="number" value={q} onChange={e=>setQ(e.target.value)}/></label><label>Projected quantity<input id="yield" type="text" readOnly value={q===""?"":String(Number(q)*3+6)}/></label></section></main>;}'
        extra['src/style.css']='body{margin:0;background:#dfeee7;color:#17372d;font:28px Segoe UI}main{max-width:1050px;margin:100px auto;padding:40px;background:#fffcf2}h1{font-size:68px;margin:10px 0}h2{font-weight:400}section{display:flex;gap:32px}label{font-size:27px;display:block}input{display:block;padding:18px;font:50px Segoe UI;width:345px;color:#153225}'
        if kind in ('react18','reactdep'):
            repo='example-lab/react18-quantity';rev='35e05d354edf2ffed68010ac88b3fdaf85e55f2d'
            html=html.replace('/src/main.tsx','/src/index.jsx')
            extra['package.json']='{"scripts":{"build":"do not execute this test string"},"dependencies":{"react":"18.3.1","react-dom":"18.3.1","unused-example-package":"1.0.0"}}'
            extra['src/templates/panel.html']='<section>{% include "panel-fragment" %}<button>Fake Apply</button></section>'
            extra['misc/prototype-editor/index.html']='<button>Fake Apply</button>'
            extra['tests/e2e/quantity.spec.ts']="test('quantity', async ({page}) => { await page.getByLabel('Quantity').fill('27'); await page.getByLabel('Quantity').fill('33'); });"
            extra['src/index.jsx']=extra.pop('src/main.tsx').replace('("root")!','("root")')
    if kind=='reactformstyle':
        repo='example-lab/local-task-desk';rev='45bc3a481b40e9cfa10da5abe18bc39cc1ef670f'
        html='<!doctype html><html lang="en"><meta charset="utf-8"><title>Local task desk</title><div id="root"></div><script type="module" src="/src/main.jsx"></script></html>'
        extra['package.json']='{"dependencies":{"react":"18.3.1","react-dom":"18.3.1"},"devDependencies":{"tailwindcss":"3.4.19"}}'
        extra['tailwind.config.cjs']='module.exports = {content:["./index.html","./src/**/*.{js,ts,jsx,tsx}"],darkMode:"class",theme:{extend:{colors:{paper:"#f5f2e9",ink:"#1c3730",spruce:"#25715a"}}},plugins:[]};'
        extra['src/desk.css']='@tailwind base; @tailwind components; @tailwind utilities; @layer components { .task-line { @apply flex items-center rounded-lg px-6 py-4; } }'
        extra['src/main.jsx']="""import {useState} from 'react';
import {createRoot} from 'react-dom/client';
import './desk.css';
const key='studio-fixture-local-task-v1';
function App(){
 const [draft,setDraft]=useState('');
 const [items,setItems]=useState(()=>JSON.parse(localStorage.getItem(key)||'null')||[{name:'Amber review',done:false},{name:'Birch sample',done:false}]);
 function sync(next){localStorage.setItem(key,JSON.stringify(next));setItems(next);}
 function add(e){e.preventDefault();if(draft.trim()){sync(items.concat({name:draft.trim(),done:false}));setDraft('');}}
 return <main className="mx-auto mt-14 max-w-4xl rounded-xl bg-paper p-12 text-ink dark:bg-ink dark:text-paper">
 <p className="mb-4 text-xl text-spruce">WORK IN VIEW</p><h1 className="mb-5 text-6xl font-semibold">Local task desk</h1>
 <p className="mb-8 text-xl">Capture a work item and carry it through to completion.</p>
 <form aria-label="Work task" onSubmit={add} className="mb-8 flex items-end gap-5">
 <label className="text-xl">Task name<input id="task" type="text" value={draft} required onChange={e=>setDraft(e.currentTarget.value)} className="mt-2 block w-96 rounded border border-spruce px-4 py-3 text-2xl"/></label>
 <button type="submit" className="rounded-lg bg-spruce px-6 py-4 text-xl text-white">Add task</button></form>
 <ul aria-label="Work items" className="space-y-2 rounded-xl bg-white p-5">{items.map((item,i)=><li key={item.name} id={'taskrow'+i} className={item.done?'task-line bg-spruce text-white':'task-line bg-paper text-ink'}>
 <input type="checkbox" checked={item.done} aria-label={'Mark '+item.name} onChange={e=>sync(items.map((x,k)=>k===i?{name:x.name,done:e.currentTarget.checked}:x))} className="mr-5 h-7 w-7"/>
 <strong className="w-72 text-2xl">{item.name}</strong><span className="text-xl">{item.done?'Complete':'In progress'}</span></li>)}</ul></main>;
}
createRoot(document.getElementById('root')).render(<App/>);"""
    dependency_tar=None
    if kind=='reactdep':
        import base64,gzip,io,tarfile
        repo='example-lab/browser-dependencies';rev='b3f73b6cd32586d54b979d9b1414f07bdbca6acd'
        dep='studioqa-output-math';slot='node_modules/'+dep
        api_url='https://registry.npmjs.org/'+dep+'/-/'+dep+'-1.0.0.tgz'
        published={'name':dep,'version':'1.0.0','type':'module','exports':{'.':{'browser':'./dist/index.mjs','default':'./dist/index.mjs'}}}
        with io.BytesIO() as buf:
            with tarfile.open(fileobj=buf,mode='w') as tar:
                for path,data in {
                    'package/package.json':json.dumps(published).encode('ascii'),
                    'package/dist/index.mjs':b'import { add } from "./math.mjs"; export const estimate=q=>add(q*6/2,6);',
                    'package/dist/math.mjs':b'export const add=(a,b)=>a+b;',
                }.items():
                    info=tarfile.TarInfo(path);info.size=len(data);tar.addfile(info,io.BytesIO(data))
            dependency_tar=gzip.compress(buf.getvalue(),mtime=0)
        integrity='sha512-'+base64.b64encode(hashlib.sha512(dependency_tar).digest()).decode('ascii')
        deps={'react':'18.3.1','react-dom':'18.3.1',dep:'1.0.0'}
        extra['package.json']=json.dumps({'dependencies':deps},separators=(',',':'))
        from tools import offline_react as R
        runtime=next(s for s in R.runtime_profiles() if s[1].name=='vendor_local_react18')
        pins=R._pinned_runtime_provenance(runtime)['dependencies']
        runtime_lock={'node_modules/'+p['name']:{'version':p['version'],'resolved':p['tarball'],
                      'integrity':p['npmDistIntegrity']} for p in pins}
        runtime_lock['node_modules/react-dom']['dependencies']={'scheduler':'^0.23.2'}
        extra['package-lock.json']=json.dumps({'lockfileVersion':3,'packages':{'':{'dependencies':deps},**runtime_lock,
            slot:{'version':'1.0.0','resolved':api_url,'integrity':integrity}
        }},separators=(',',':'))
        extra['src/Desk.tsx']='import {estimate} from "studioqa-output-math";'+extra['src/Desk.tsx'].replace('String(Number(q)*3+6)','String(estimate(Number(q)))')
    if kind not in ('text','graphic','ledger','typescript','datafile','nativefields','react','react18','entrytriage','ink','reactdep','reactformstyle','same-entry-hash','wrong-entry-after-action','nested-module-workspace','nested-module-missing'):raise ValueError('Unrecognized synthetic case')
    from tools.job_storage import archive_dir,job_dir
    folder=archive_dir(new=True);folder.mkdir(exist_ok=True,parents=True)
    z=secure(folder,kind+'-fixture-'+ secrets.token_hex(7)+'.zip')
    with zipfile.ZipFile(z,'x') as bundle:
        root=repo.split('/')[1]+'-'+rev+'/'
        bundle.writestr(root+'README.md',('# Quantity Desk\n\nCompare the measured quantity and projected batch output.\n' if kind in ('react','react18','reactdep') else '# Local task desk\n\nCreate a work item in a private local board and track its completion.\n' if kind=='reactformstyle' else '# Draftboard\n\nDraw and compare real brush strokes.\n' if kind=='ink' else '# Batch yield\n\nCompare the projected yield for two quantities of the same batch.\n' if kind=='nativefields' else '# Grid Study\n\nOpen local data and sort a table by measured values.\n' if kind in ('datafile','same-entry-hash','nested-module-workspace','nested-module-missing') else '# Work Ledger\n\nTrack a small queue from entry through completion.\n' if kind=='ledger' else '# Mosaic Study\n\nCompare how a pattern changes across two proportions.\n' if kind=='graphic' else '# Amount Study\n\nCompare an initial amount and its transformed output in the same workspace.\n'))
        bundle.writestr(root+entry_name,html)
        for name,payload in extra.items():bundle.writestr(root+name,payload)
    if kind=='reactdep':
        from tools.registry_prepare import run as prepare_public
        def local_tar(pin):
            assert pin.url==api_url and pin.integrity==integrity
            return dependency_tar
        with patch('tools.browser_vendor.fetch_official',side_effect=local_tar):
            staging=prepare_public(z,repo,rev,sha(z))
        assert len(staging['attempts'])==1 and staging['attempts'][0]['status']=='qualified',staging
        assert staging['attempts'][0].get('dependencyGraph'),staging
    events=[];client=TestClient(api.app,base_url='http://127.0.0.1:44328')
    page=client.get('/');assert page.status_code==200 and 'diagForm' in page.text
    token=re.search('name="session" content="([0-9a-f]+)"',page.text)[1]
    transport=client.post('/api/diagnosis',headers={'x-session':token},json={'url':'https://notgithub.example/private'});assert transport.status_code==400
    from contextlib import nullcontext
    def capture_without_publishing(doc,archive,update):
        # Test-only mode for scarce system disk. Real gate + real narrative;
        # deliberately never enter director/publisher and never represent a film.
        import subprocess
        did=doc['id'];script=secure(ROOT,'tools','narrative_capture.py')
        x=subprocess.run([sys.executable,'-ISB',str(script),'--diagnosis-id',did,'--archive',str(archive)],
                         cwd=ROOT,timeout=180,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        manifest=secure(job_dir(did),'narrative','narrative.json')
        if not manifest.is_file():raise ValueError('Synthetic verification did not write a narrative receipt.')
        narrative=json.loads(manifest.read_bytes())
        update('capture','fixture_capture_only' if narrative.get('status')=='verified' else 'failed',narrative.get('reason',''),
               capturedSteps=len(narrative.get('steps',[])),filmPass=False,narrativeStatus=narrative.get('status'))
    with patch.object(github_trial,'pin_selection',return_value=github_trial.refs.Selection(repo,rev,'main','default')),patch.object(github_trial,'download',return_value=(z,sha(z),z.stat().st_size,'fixture://local-controlled')), (patch.object(github_trial,'finish_campaign',capture_without_publishing) if capture_only else nullcontext()):
        res=client.post('/api/diagnosis',headers={'x-session':token},json={'url':'https://github.com/'+repo})
        assert res.status_code==202,res.text
        did=res.json()['id'];until=time.monotonic()+500
        while time.monotonic()<until:
            st=client.get('/api/diagnosis/status').json()['task']
            cur=st.get('current') or {}
            if cur.get('stage') and (not events or events[-1]!=cur['stage']):events.append(cur['stage'])
            if not st['busy']:break
            time.sleep(.6)
        receipt=client.get('/diagnosis/'+did+'/receipt.json').json()
    print(json.dumps(dict(id=did,stage=receipt.get('stage'),status=receipt.get('status'),reason=receipt.get('reason'),source=receipt.get('sourceClass'),events=events,nativeCandidate=receipt.get('nativeCandidate')),ensure_ascii=True),flush=True)
    assert receipt.get('sourceClass')=='synthetic-local-fixture',receipt
    if kind in ('same-entry-hash','wrong-entry-after-action'):
        trial=json.loads(secure(job_dir(did),'trial.json').read_bytes())
        from tools.preview_contract import selected
        attempts=[a for g in trial['runs'] for a in g.get('attempts',[])]
        if kind=='wrong-entry-after-action':
            assert receipt.get('status')=='failed' and not receipt.get('nativeCandidate')
            assert not trial['evidence'] and not trial.get('chosenEvidence')
            assert any(g.get('previewHealth',{}).get('entry')=='index.html' for g in trial['runs'])
            assert any(a.get('reason')=='ready_preview_entry_changed' for a in attempts)
            print(json.dumps({'entryAliasRejected':True,'afterNativeClick':True,'id':did}))
            return 0
        assert receipt.get('status')=='fixture_capture_only' and receipt.get('capturedSteps')==2
        assert selected(trial,sha(z),need_action=True)['entry']=='index.html'
        assert trial['chosenEvidence']=={'entry':'index.html','takeIds':[0]}
        n=json.loads(secure(job_dir(did),'narrative','narrative.json').read_bytes())
        assert n['previewContract']=='studio/ready-preview/v2' and n['seedEntry']=='index.html'
        print(json.dumps({'sameEntryHashAccepted':True,'linkedNativeResults':2,'id':did}))
    if kind in ('nested-module-workspace','nested-module-missing'):
        from tools.preview_contract import selected
        trial=json.loads(secure(job_dir(did),'trial.json').read_bytes())
        if kind=='nested-module-missing':
            assert receipt.get('status')=='failed' and receipt.get('stage')=='build'
            assert receipt.get('reason')=='required_static_module_missing_from_entry_assets'
            assert not trial.get('browser') and not trial['evidence']
            print(json.dumps({'wrongRootHomonymRejected':True,'id':did}))
            return 0
        assert receipt.get('status')=='fixture_capture_only' and receipt.get('capturedSteps')==2
        assert selected(trial,sha(z),need_action=True)['entry']=='dist/index.html'
        modules=trial['runs'][0]['staticModulePreflight']
        assert modules['status']=='verified' and modules['localImportMappings']==1 and modules['resolvedStaticEdges']==2
        print(json.dumps({'nestedEntry':'dist/index.html','linkedNativeResults':2,'moduleReceipt':modules,'id':did}))
    if kind=='entrytriage' and receipt.get('status') in ('fixture_capture_only','fixture_candidate'):
        gate=json.loads(secure(job_dir(did),'trial.json').read_bytes())
        rows={r['path']:r for r in gate['entryTriage']['rows']}
        assert rows['index.html']['reason']=='unrendered_template_not_product_entry'
        assert rows['misc/prototype-editor/index.html']['reason']=='prototype_not_product_entry'
        assert gate['runs'] and {r['entry'] for r in gate['runs']}=={'dist/index.html'},gate['runs']
        assert gate['operationStudy']['sequenceCount']>=1
    if kind=='react18' and receipt.get('status') in ('fixture_capture_only','fixture_candidate'):
        gate=json.loads(secure(job_dir(did),'trial.json').read_bytes())
        recipe=gate['runs'][0]['staticBuild']
        assert recipe['versions']['react']=='18.3.1' and recipe['packageQualification']['additionalDeclaredButNotLoaded']==1
        rows={r['path']:r for r in gate['entryTriage']['rows']}
        assert rows['src/templates/panel.html']['reason']=='unrendered_template_not_product_entry'
        assert rows['misc/prototype-editor/index.html']['reason']=='prototype_not_product_entry'
        assert {r['entry'] for r in gate['runs']}=={'index.html'}
    if kind=='reactdep' and receipt.get('status') in ('fixture_capture_only','fixture_candidate'):
        gate=json.loads(secure(job_dir(did),'trial.json').read_bytes())
        recipe=gate['runs'][0]['staticBuild']
        assert recipe['versions']['react']=='18.3.1' and recipe['publicBrowserDependencyGraph']
        assert recipe['packageQualification']['runtimePackageBinding']=='exact-official-npm-runtime'
        assert recipe['staticImportParser']=='typescript-5.9.3-ast' and recipe['networkFetch'] is False and recipe['trustedRegistryPreflight'] is False
        assert sum(x.endswith('.mjs') and '/dependency-' in x for x in recipe['vendorFiles'])==2
    if kind=='ink' and receipt.get('status') in ('fixture_capture_only','fixture_candidate'):
        n=json.loads(secure(job_dir(did),'narrative','narrative.json').read_bytes())
        a,b=n['steps']
        assert a['resultKind']==b['resultKind']=='ink-canvas'
        assert a['surface']['afterSig']==b['surface']['beforeSig'] and b['linkage']=='second_stroke_on_same_canvas_preserved_first_stroke'
        assert all(row['rawCDPFrames']>=1 and row['resultIsLiteralText'] is False for row in (a,b))
    if capture_only:
        if receipt.get('status')!='fixture_capture_only' or receipt.get('capturedSteps')!=2:return 2
        assert receipt.get('filmPass') is False and not receipt.get('nativeCandidate')
        return 0
    if receipt.get('status')=='fixture_candidate':
        assert receipt.get('filmPass') is False and not receipt.get('nativeCandidate')
        work=secure(job_dir(did),'qa-screening',receipt['fixtureCandidate']);m=json.loads((work/'review.json').read_text('utf8'));assert sha(work/'film.mp4')==m['sha256']
    else:return 2
    assert m['provenance']=='synthetic-local-regression' and m['releaseApproved'] is False
    print(json.dumps(dict(sourceTake=m['sourceClipSha256'],nativeChecks=m['cut']['nativeDecodedChecks'],duration=m['duration'],outputSha=m['sha256']),ensure_ascii=True),flush=True)
    return 0
if __name__=='__main__':sys.exit(run(sys.argv[1] if len(sys.argv)>1 else 'text','--capture-only' in sys.argv[2:]))
