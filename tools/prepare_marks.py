"""Flatten local Lucide paths once for the offline rasterizer, preserving license."""
import json,sys,subprocess,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
src=Path(sys.argv[1]).resolve()/'node_modules/lucide-react'
out=Path(__file__).resolve().parents[1]/'backend/editing'
source=json.loads(subprocess.check_output(['node','-e',"""
const {icons}=require(process.argv[1]), result={};
for(const [key,icon] of Object.entries(icons)){
 result[key.replace(/([a-z0-9])([A-Z])/g,'$1-$2').toLowerCase()]=icon.render({}).props.iconNode
}
console.log(JSON.stringify(result));
""",str(src)]))
with sync_playwright() as w:
    b=w.chromium.launch(channel='msedge',headless=True)
    page=b.new_page(offline=True)
    data=page.evaluate("""entries=>{
        let res={};
        let root=document.createElementNS('http://www.w3.org/2000/svg','svg');document.body.appendChild(root);
        for (let [id,items] of Object.entries(entries)){
            let group=[];
            for(let [tag,props] of items){
                let el=document.createElementNS(root.namespaceURI,tag);
                for(let [k,v] of Object.entries(props))el.setAttribute(k,v);
                root.appendChild(el);
                if(!el.getTotalLength)continue
                let len=el.getTotalLength(),steps=Math.max(2,Math.ceil(len*2.8)),line=[],last;
                for(let i=0;i<=steps;i++){
                    let p=el.getPointAtLength(len*i/steps);
                    if(last&&Math.hypot(p.x-last.x,p.y-last.y)>1){group.push(line);line=[]}
                    line.push(Math.round(p.x*10),Math.round(p.y*10));last=p;
                }
                group.push(line);el.remove()
            }
            if(group.length)res[id]=group
        }
        return res
    }""",source)
    b.close()
import re
for k,v in list(data.items()):data[re.sub('([a-z])([0-9])',r'\1-\2',k)]=v
(out/'lucide.json').write_text(json.dumps(data,separators=(',',':')),'utf8')
shutil.copyfile(src/'LICENSE',out/'Lucide-LICENSE.txt')
print(len(data))
